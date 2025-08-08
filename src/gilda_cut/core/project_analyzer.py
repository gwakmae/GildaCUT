import os
import json
import subprocess
import networkx as nx
import sys
import tempfile
import re
from collections import defaultdict
from radon.complexity import cc_visit
from radon.raw import analyze as raw_analyze
from .models import AnalyzedFile
from gilda_cut.utils.built_in_filters import (
    TARGET_SOURCE_CODE_EXTENSIONS, EXCLUDED_DIRS, EXCLUDED_DIR_SUFFIXES,
    EXCLUDED_FILENAMES, EXCLUDED_SUFFIXES
)
from PyQt6.QtCore import QObject, pyqtSignal

class AnalysisResult:
    def __init__(self, files: list[AnalyzedFile], graph: nx.DiGraph, project_type: str):
        self.files = files
        self.graph = graph
        self.project_type = project_type

class ProjectAnalyzer(QObject):
    analysis_finished = pyqtSignal(AnalysisResult)
    progress_updated = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self, project_path):
        super().__init__()
        self.project_path = project_path
        self._is_cancelled = False

    def cancel(self): 
        self._is_cancelled = True
    
    def _normalize_path(self, path): 
        return os.path.normcase(os.path.abspath(path))

    def run(self):
        try:
            dependents_map, graph, project_type = defaultdict(int), nx.DiGraph(), "unknown"
            
            project_file_to_analyze = self._find_csharp_project_file()
            if project_file_to_analyze:
                project_type = "csharp"
                dependents_map, graph = self._analyze_csharp_dependencies(project_file_to_analyze)
            elif any(fname.endswith('.py') for _, _, fnames in os.walk(self.project_path) for fname in fnames):
                project_type = "python"
                dependents_map, graph = self._analyze_python_dependencies(self.project_path)

            if self._is_cancelled: 
                return
            
            analyzed_files = self._analyze_individual_files(self.project_path, dependents_map)
            if self._is_cancelled: 
                return

            # --- ✨✨✨ Blazor 프로젝트 지원 강화 ✨✨✨ ---
            # 종속성 분석에 포함되지 않은 파일(예: JS, CSS)도 리스크 맵에 표시되도록 노드를 추가합니다.
            for file in analyzed_files:
                normalized_path = self._normalize_path(file.file_path)
                if not graph.has_node(normalized_path):
                    graph.add_node(normalized_path)

            result = AnalysisResult(analyzed_files, graph, project_type)
            self.analysis_finished.emit(result)
        except Exception as e:
            self.error_occurred.emit(f"An unexpected error occurred: {e}")

    def _find_csharp_project_file(self):
        for f in os.listdir(self.project_path):
            if f.endswith(".sln"): 
                return os.path.join(self.project_path, f)
        for root, _, files in os.walk(self.project_path):
            for f in files:
                if f.endswith(".csproj"): 
                    return os.path.join(root, f)
        return None

    def _analyze_csharp_dependencies(self, project_file_path):
        self.progress_updated.emit(f"C# project detected. Analyzing '{os.path.basename(project_file_path)}'...")
        dependents_map, graph = defaultdict(int), nx.DiGraph()
        output_file = None
        try:
            if getattr(sys, 'frozen', False):
                base_path = os.path.dirname(sys.executable)
            else:
                base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
            analyzer_path = os.path.join(base_path, "bin", "GildaCut.CSharp.Analyzer.exe")
            
            if not os.path.exists(analyzer_path):
                self.error_occurred.emit(f"C# Analyzer not found: {analyzer_path}")
                return dependents_map, graph

            with tempfile.NamedTemporaryFile(mode='w', delete=False, suffix='.json', encoding='utf-8') as tmp:
                output_file = tmp.name
            
            cmd = [analyzer_path, project_file_path, output_file]
            
            startupinfo = None
            if sys.platform == "win32":
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
            result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", startupinfo=startupinfo)
            
            if result.returncode != 0:
                self.error_occurred.emit(f"C# analyzer failed. Check console for details.")
                print(f"[C# Analyzer STDERR]:\n{result.stderr.strip()}")
                return dependents_map, graph

            with open(output_file, 'r', encoding='utf-8') as f:
                json_output = f.read()

            if json_output:
                data = json.loads(json_output)
                dependents_map = {self._normalize_path(k): v for k, v in data.get("dependentsCount", {}).items()}
                for dep in data.get("dependencies", []):
                    source = self._normalize_path(dep["source"])
                    target = self._normalize_path(dep["target"])
                    graph.add_node(source); graph.add_node(target)
                    graph.add_edge(source, target)
        except Exception as e:
            self.error_occurred.emit(f"Python failed to run C# analyzer: {e}")
        finally:
            if output_file and os.path.exists(output_file):
                os.remove(output_file)
            
        return defaultdict(int, dependents_map), graph

    def _analyze_python_dependencies(self, path):
        self.progress_updated.emit("Python project detected. Analyzing dependencies...")
        dependents_map, graph = defaultdict(int), nx.DiGraph()
        
        try:
            # 1. pydeps 설치 확인 및 자동 설치
            try:
                import pydeps
            except ImportError:
                self.progress_updated.emit("Installing pydeps package...")
                try:
                    subprocess.run([sys.executable, "-m", "pip", "install", "pydeps"], 
                                 check=True, capture_output=True)
                    import pydeps
                except Exception as install_error:
                    self.progress_updated.emit(f"Failed to install pydeps: {install_error}")
                    return self._fallback_dependency_analysis(path)
            
            # 2. 프로젝트 구조 분석 개선
            source_path = path  # 기본적으로 프로젝트 루트를 사용
            
            # src 폴더가 있으면 사용
            src_path = os.path.join(path, 'src')
            if os.path.isdir(src_path):
                source_path = src_path
            
            # 3. Python 파일이 있는 모든 패키지/모듈 찾기
            python_modules = []
            
            # __init__.py가 있는 정식 패키지 찾기
            for item in os.listdir(source_path):
                item_path = os.path.join(source_path, item)
                if (os.path.isdir(item_path) and 
                    os.path.exists(os.path.join(item_path, '__init__.py'))):
                    python_modules.append(item)
            
            # 패키지가 없다면 개별 Python 파일들로 분석 시도
            if not python_modules:
                for item in os.listdir(source_path):
                    if item.endswith('.py') and not item.startswith('_'):
                        python_modules.append(item[:-3])  # .py 확장자 제거
            
            if not python_modules:
                self.progress_updated.emit("No Python modules found for dependency analysis.")
                return self._fallback_dependency_analysis(path)
            
            # 4. pydeps 실행 및 결과 파싱
            for module_name in python_modules[:1]:  # 첫 번째 모듈만 분석 (성능상)
                try:
                    cmd = ["python", "-m", "pydeps", module_name, 
                           "--no-output", "--show-raw-names", "--json"]
                    
                    result = subprocess.run(cmd, cwd=source_path, 
                                          capture_output=True, text=True, 
                                          timeout=30, encoding="utf-8")
                    
                    if result.returncode != 0:
                        self.progress_updated.emit(f"pydeps failed for {module_name}, trying fallback...")
                        continue
                    
                    if not result.stdout.strip():
                        continue
                    
                    pydeps_data = json.loads(result.stdout)
                    path_map = {mod.get("name"): self._normalize_path(mod.get("path")) 
                               for mod in pydeps_data if mod.get("path")}
                    
                    for module_data in pydeps_data:
                        source_path_abs = self._normalize_path(module_data.get("path"))
                        if not source_path_abs:
                            continue
                        graph.add_node(source_path_abs)
                        
                        for imp in module_data.get("imports", []):
                            target_path_abs = path_map.get(imp.get("name"))
                            if target_path_abs and target_path_abs != source_path_abs:
                                dependents_map[target_path_abs] += 1
                                graph.add_edge(source_path_abs, target_path_abs)
                    
                    break  # 성공하면 루프 종료
                    
                except (subprocess.TimeoutExpired, json.JSONDecodeError) as e:
                    self.progress_updated.emit(f"Error analyzing {module_name}: {e}")
                    continue
        
        except Exception as e:
            self.progress_updated.emit(f"Python dependency analysis failed: {e}")
            return self._fallback_dependency_analysis(path)
        
        # 결과가 없으면 fallback 사용
        if not graph.nodes():
            return self._fallback_dependency_analysis(path)
        
        return dependents_map, graph

    def _fallback_dependency_analysis(self, path):
        """pydeps가 실패했을 때 사용할 간단한 import 분석"""
        self.progress_updated.emit("Using fallback dependency analysis...")
        dependents_map, graph = defaultdict(int), nx.DiGraph()
        
        try:
            python_files = []
            for root, dirs, files in os.walk(path):
                # 제외 디렉토리 건너뛰기
                dirs[:] = [d for d in dirs if d not in {'__pycache__', '.git', 'venv', '.venv', 'node_modules'}]
                
                for file in files:
                    if file.endswith('.py'):
                        python_files.append(os.path.join(root, file))
            
            # 간단한 import 분석
            import_pattern = re.compile(r'^\s*(?:from\s+(\S+)\s+import|import\s+(\S+))', re.MULTILINE)
            
            for file_path in python_files:
                try:
                    with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                        content = f.read()
                    
                    normalized_file = self._normalize_path(file_path)
                    graph.add_node(normalized_file)
                    
                    matches = import_pattern.findall(content)
                    for match in matches:
                        imported_module = match[0] or match[1]
                        if not imported_module:
                            continue
                        
                        # 프로젝트 내 모듈인지 확인
                        for other_file in python_files:
                            if other_file == file_path:
                                continue
                            
                            other_normalized = self._normalize_path(other_file)
                            module_name = os.path.splitext(os.path.basename(other_file))[0]
                            
                            if imported_module.endswith(module_name) or imported_module == module_name:
                                dependents_map[other_normalized] += 1
                                graph.add_edge(normalized_file, other_normalized)
                                break
                
                except Exception as e:
                    print(f"Error during fallback analysis of {file_path}: {e}")
                    continue
        
        except Exception as e:
            self.progress_updated.emit(f"Fallback analysis failed: {e}")
        
        return dependents_map, graph
        
    def _analyze_individual_files(self, path, dependents_map):
        self.progress_updated.emit("Scanning files and calculating metrics...")
        results = []
        file_list = self._collect_files_to_analyze(path)
        total_files = len(file_list)
        for i, file_path in enumerate(file_list):
            if self._is_cancelled: 
                break
            if i % 20 == 0: 
                self.progress_updated.emit(f"Analyzing... ({i+1}/{total_files})")
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f: 
                    source_code = f.read()
                if not source_code.strip(): 
                    continue
                line_count, avg_complexity = self._calculate_metrics(file_path, source_code)
                
                normalized_path = self._normalize_path(file_path)
                dependents_count = dependents_map.get(normalized_path, 0)
                
                results.append(AnalyzedFile(file_path=file_path, line_count=line_count, complexity=int(avg_complexity), dependents_count=dependents_count))
            except Exception as e: 
                print(f"Error analyzing file {file_path}: {e}")
        return results

    def _collect_files_to_analyze(self, path):
        file_list = []
        for root, dirs, files in os.walk(path, topdown=True):
            dirs[:] = [d for d in dirs if d not in EXCLUDED_DIRS and not any(d.endswith(s) for s in EXCLUDED_DIR_SUFFIXES)]
            for filename in files:
                if (filename in EXCLUDED_FILENAMES or filename.endswith(tuple(EXCLUDED_SUFFIXES)) or
                        not any(filename.endswith(ext) for ext in TARGET_SOURCE_CODE_EXTENSIONS)):
                    continue
                file_list.append(os.path.join(root, filename))
        return file_list

    def _calculate_metrics(self, file_path, source_code):
        if file_path.endswith(".py"):
            try:
                raw = raw_analyze(source_code)
                cc = cc_visit(source_code)
                complexity = sum(c.complexity for c in cc) / len(cc) if cc else 1
                return raw.lloc, complexity
            except Exception: 
                return len(source_code.splitlines()), 1
        else:
            return len(source_code.splitlines()), 1