import matplotlib
from PyQt6.QtWidgets import QWidget, QVBoxLayout
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from gilda_cut.core.models import AnalyzedFile
from PyQt6.QtCore import pyqtSignal

matplotlib.use('QtAgg')

class MplCanvas(FigureCanvas):
    def __init__(self, parent=None):
        fig = Figure(figsize=(5, 4), dpi=100)
        self.axes = fig.add_subplot(111)
        super(MplCanvas, self).__init__(fig)
        self.setParent(parent)

class PriorityMatrixView(QWidget):
    point_clicked = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.canvas = MplCanvas(self)
        layout.addWidget(self.canvas)

        self.analyzed_files = []
        self.scatter_plot = None
        self._initialize_plot()
        self.canvas.mpl_connect('pick_event', self.on_pick)

    def _initialize_plot(self):
        self.canvas.axes.clear()
        self.canvas.axes.set_title("Priority Matrix")
        self.canvas.axes.set_xlabel("Code Line Count")
        self.canvas.axes.set_ylabel("Complexity")
        self.canvas.axes.grid(True, linestyle='--', alpha=0.6)
        self.canvas.draw()

    def update_plot(self, analyzed_files: list[AnalyzedFile]):
        self.analyzed_files = analyzed_files
        self._initialize_plot()
        if not self.analyzed_files: return

        lines = [file.line_count for file in self.analyzed_files]
        complexity = [file.complexity for file in self.analyzed_files]
        
        self.scatter_plot = self.canvas.axes.scatter(lines, complexity, alpha=0.75, picker=5)
        
        max_complexity = max(complexity) if complexity else 1
        self.canvas.axes.set_ylim(bottom=0, top=max_complexity * 1.5)
        self.canvas.draw()
    
    def on_pick(self, event):
        if event.artist != self.scatter_plot or not len(event.ind): return
        clicked_index = event.ind[0]
        file_path = self.analyzed_files[clicked_index].file_path
        self.point_clicked.emit(file_path)
        self.highlight_point_by_path(file_path)

    def highlight_point_by_path(self, path_to_highlight: str):
        if not self.scatter_plot or not self.analyzed_files: return
        
        try:
            index_to_highlight = [f.file_path for f in self.analyzed_files].index(path_to_highlight)
            
            # 모든 점의 색상과 크기를 기본값으로 초기화
            facecolors = self.scatter_plot.get_facecolors()
            sizes = [36] * len(self.analyzed_files) # Matplotlib 기본 크기
            # 기본 색상(파란색)으로 리셋 (RGBA)
            original_color = self.scatter_plot.get_facecolors().mean(axis=0) # 평균 색상
            if len(facecolors) > 0:
                 facecolors[:, :] = original_color

            # 선택된 점의 색상과 크기를 변경
            facecolors[index_to_highlight] = [1, 0, 0, 1] # 빨간색
            sizes[index_to_highlight] = 150 # 더 크게

            self.scatter_plot.set_facecolors(facecolors)
            self.scatter_plot.set_sizes(sizes)
            self.canvas.draw()
        except (ValueError, IndexError):
            # 파일이 목록에 없거나 인덱스가 잘못된 경우 무시
            pass