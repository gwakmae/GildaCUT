import matplotlib
import networkx as nx
from PyQt6.QtWidgets import QWidget, QVBoxLayout
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from gilda_cut.core.models import AnalyzedFile
from PyQt6.QtCore import pyqtSignal
import os

matplotlib.use('QtAgg')

class MplCanvas(FigureCanvas):
    def __init__(self, parent=None):
        fig = Figure(figsize=(5, 4), dpi=100)
        self.axes = fig.add_subplot(111)
        super(MplCanvas, self).__init__(fig)
        self.setParent(parent)

class RiskMapView(QWidget):
    node_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.canvas = MplCanvas(self)
        layout.addWidget(self.canvas)
        self.graph = nx.DiGraph()
        self.analyzed_files = []
        self.pos = None
        self.pick_scatter = None
        self._initialize_plot()
        self.canvas.mpl_connect('pick_event', self.on_pick)

    def _initialize_plot(self, message="Analyze a project to see the Risk Map."):
        self.canvas.axes.clear()
        self.canvas.axes.set_title("Refactoring Risk Map")
        self.canvas.axes.text(0.5, 0.5, message, ha='center', va='center',
                               fontsize=10, style='italic', color='grey',
                               transform=self.canvas.axes.transAxes)
        self.canvas.axes.axis('off')
        self.canvas.draw()

    def update_plot(self, analyzed_files: list[AnalyzedFile], graph: nx.DiGraph, project_type: str):
        self.analyzed_files = analyzed_files
        # 그래프의 노드 이름을 표준화된 경로로 저장
        self.graph = nx.relabel_nodes(graph, {node: self._normalize_path(node) for node in graph.nodes()})
        
        self.canvas.axes.clear()

        title_map = {"python": "Python Dependency Risk Map", "csharp": "C# Dependency Risk Map"}
        self.canvas.axes.set_title(title_map.get(project_type, "Refactoring Risk Map"))
        self.canvas.axes.axis('off')

        if self.graph.number_of_nodes() == 0:
            message = "No dependencies found to build the map."
            if project_type == "unknown":
                message = "Dependency analysis not available for this project type."
            self.canvas.axes.text(0.5, 0.5, message, ha='center', va='center', transform=self.canvas.axes.transAxes)
            self.canvas.draw()
            return
        
        file_map = {self._normalize_path(f.file_path): f for f in self.analyzed_files}
        
        node_sizes = [file_map.get(node, AnalyzedFile("", 1, 1, 0)).line_count * 3 + 150 for node in self.graph.nodes()]
        node_colors = ['#ff7675' if file_map.get(node, AnalyzedFile("", 1, 1, 0)).complexity > 20
                       else '#ffeaa7' if file_map.get(node, AnalyzedFile("", 1, 1, 0)).complexity > 10
                       else '#74b9ff' for node in self.graph.nodes()]

        self.pos = nx.spring_layout(self.graph, seed=42, k=0.8)
        labels = {node: os.path.basename(node) for node in self.graph.nodes()}
        
        nx.draw_networkx(self.graph, self.pos, ax=self.canvas.axes, labels=labels,
                         node_size=node_sizes, node_color=node_colors, font_size=8,
                         width=0.5, alpha=0.7, edgecolors='grey', arrows=True)
        
        node_positions = list(self.pos.values())
        if node_positions:
            px, py = zip(*node_positions)
            self.pick_scatter = self.canvas.axes.scatter(px, py, s=node_sizes, alpha=0.0, picker=True)

        self.canvas.draw()
        
    def _normalize_path(self, path): return os.path.normcase(os.path.abspath(path))

    def on_pick(self, event):
        if event.artist != self.pick_scatter or not event.ind: return
        node_path = list(self.pos.keys())[event.ind[0]]
        # 원본 파일 경로를 찾아서 반환 (사용자에게 보여주기 위함)
        for f in self.analyzed_files:
            if self._normalize_path(f.file_path) == node_path:
                self.node_clicked.emit(f.file_path)
                break

    def highlight_node(self, path_to_highlight):
        if not hasattr(self, 'pick_scatter') or self.pick_scatter is None: return
        
        # 비교 전에 입력 경로도 표준화
        norm_path_to_highlight = self._normalize_path(path_to_highlight)
        
        if norm_path_to_highlight in self.graph:
            nodes_list = list(self.graph.nodes())
            edgecolors = []
            linewidths = []
            
            successors = list(self.graph.successors(norm_path_to_highlight))
            predecessors = list(self.graph.predecessors(norm_path_to_highlight))

            for node in nodes_list:
                if node == norm_path_to_highlight:
                    edgecolors.append((0.8, 0.0, 0.4, 1.0)) # deeppink
                    linewidths.append(3.0)
                elif node in successors:
                    edgecolors.append((1.0, 0.5, 0.0, 1.0)) # orange
                elif node in predecessors:
                    edgecolors.append((0.5, 0.0, 0.8, 1.0)) # purple
                else:
                    edgecolors.append((0.5, 0.5, 0.5, 1.0)) # grey
            
            node_collection = [c for c in self.canvas.axes.collections if isinstance(c, matplotlib.collections.PathCollection) and c != self.pick_scatter]
            if node_collection:
                node_collection[0].set_edgecolors(edgecolors)
                node_collection[0].set_linewidths(linewidths)
                
            self.canvas.draw()