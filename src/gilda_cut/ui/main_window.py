from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QPushButton, QFileDialog, QSplitter,
    QHBoxLayout, QLabel, QLineEdit, QFormLayout, QStatusBar
)
from PyQt6.QtCore import Qt, QThread
from gilda_cut.ui.widgets.smart_file_table import SmartFileTable
from gilda_cut.ui.widgets.risk_map_view import RiskMapView
from gilda_cut.ui.widgets.priority_matrix_view import PriorityMatrixView
from gilda_cut.core.project_analyzer import ProjectAnalyzer, AnalysisResult

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GildaCut - Refactoring Intelligence Dashboard")
        self.setGeometry(100, 100, 1400, 900)

        self.analyzed_data = []
        self.analysis_thread = None
        self.analyzer = None

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)

        # 상단 컨트롤 패널
        top_panel = QWidget()
        top_layout = QHBoxLayout(top_panel)
        self.select_folder_button = QPushButton("Select Project Folder to Analyze")
        self.select_folder_button.clicked.connect(self._on_select_folder)
        top_layout.addWidget(self.select_folder_button, 1)

        form_widget = QWidget()
        form_layout = QFormLayout(form_widget)
        self.threshold_input = QLineEdit("400")
        self.threshold_input.setFixedWidth(100)
        self.threshold_input.textChanged.connect(self._on_threshold_changed)
        form_layout.addRow(QLabel("Highlight lines over:"), self.threshold_input)
        top_layout.addWidget(form_widget)
        main_layout.addWidget(top_panel)

        # 메인 분석 뷰
        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.file_table = SmartFileTable()
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        self.risk_map = RiskMapView()
        self.priority_matrix = PriorityMatrixView()
        right_layout.addWidget(self.risk_map)
        right_layout.addWidget(self.priority_matrix)
        splitter.addWidget(self.file_table)
        splitter.addWidget(right_panel)
        splitter.setSizes([800, 600])
        main_layout.addWidget(splitter, 1)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)

        self._connect_signals()

    def _connect_signals(self):
        self.file_table.selectionModel().selectionChanged.connect(self._on_table_selection_changed)
        self.priority_matrix.point_clicked.connect(self._on_view_item_selected)
        self.risk_map.node_clicked.connect(self._on_view_item_selected)

    def _on_select_folder(self):
        folder_path = QFileDialog.getExistingDirectory(self, "Select Folder")
        if not folder_path:
            return

        self.select_folder_button.setEnabled(False)
        self.status_bar.showMessage(f"Starting analysis on {folder_path}...")
        
        # --- ✨ 핵심 수정: 안전한 스레드 관리 ---
        # 이전 스레드가 남아있으면 확실하게 정리
        if self.analysis_thread is not None and self.analysis_thread.isRunning():
            self.analyzer.cancel()
            self.analysis_thread.quit()
            self.analysis_thread.wait(5000) # 5초간 대기

        # 매번 새로운 스레드와 분석기 객체 생성
        self.analysis_thread = QThread()
        self.analyzer = ProjectAnalyzer(folder_path)
        self.analyzer.moveToThread(self.analysis_thread)

        # 시그널 연결
        self.analyzer.analysis_finished.connect(self._on_analysis_finished)
        self.analyzer.progress_updated.connect(self.status_bar.showMessage)
        self.analyzer.error_occurred.connect(self._on_error_occurred)
        
        self.analysis_thread.started.connect(self.analyzer.run)
        
        # 스레드가 끝나면 analyzer 객체는 자동으로 삭제되도록 연결
        self.analysis_thread.finished.connect(self.analyzer.deleteLater)
        # 스레드가 끝나면 최종 정리 함수 호출
        self.analysis_thread.finished.connect(self._on_thread_finished)
        
        self.analysis_thread.start()

    def _on_analysis_finished(self, result: AnalysisResult):
        """분석 완료 시그널을 받았을 때 UI를 업데이트합니다."""
        self.analyzed_data = result.files
        self.file_table.set_data(result.files)
        self.priority_matrix.update_plot(result.files)
        
        # 'project_type' 인자를 추가로 전달합니다.
        self.risk_map.update_plot(result.files, result.graph, result.project_type)
        
        self._on_threshold_changed()
        
        self.status_bar.showMessage(f"Analysis complete. Found {len(result.files)} source files.", 5000)
        # 스레드 종료 신호 보내기
        if self.analysis_thread:
            self.analysis_thread.quit()

    def _on_error_occurred(self, error_message: str):
        """오류 발생 시 UI를 안전하게 복구하는 슬롯"""
        self.status_bar.showMessage(f"Error: {error_message}", 10000)
        if self.analysis_thread:
            self.analysis_thread.quit()

    def _on_thread_finished(self):
        """스레드가 완전히 종료된 후 호출되는 슬롯"""
        self.select_folder_button.setEnabled(True)
        # 스레드 객체 참조를 안전하게 제거
        self.analysis_thread.deleteLater()
        self.analysis_thread = None
        self.analyzer = None
        print("[DEBUG] Analysis thread and analyzer have been cleaned up.")

    def _on_table_selection_changed(self):
        if not self.analyzed_data: return
        selected = self.file_table.selectionModel().selectedRows()
        if not selected: return
        
        file_path = selected[0].sibling(selected[0].row(), 1).data()
        
        self.priority_matrix.blockSignals(True)
        self.risk_map.blockSignals(True)
        
        self.priority_matrix.highlight_point_by_path(file_path)
        self.risk_map.highlight_node(file_path)
        
        self.priority_matrix.blockSignals(False)
        self.risk_map.blockSignals(False)
    
    def _on_view_item_selected(self, file_path: str):
        self.file_table.blockSignals(True)
        self.file_table.select_row_by_path(file_path)
        self.file_table.blockSignals(False)
        
        if self.sender() is self.priority_matrix:
            self.risk_map.blockSignals(True)
            self.risk_map.highlight_node(file_path)
            self.risk_map.blockSignals(False)
        elif self.sender() is self.risk_map:
            self.priority_matrix.blockSignals(True)
            self.priority_matrix.highlight_point_by_path(file_path)
            self.priority_matrix.blockSignals(False)

    def _on_threshold_changed(self):
        try:
            threshold = int(self.threshold_input.text())
        except (ValueError, TypeError):
            threshold = 0
        self.file_table.highlight_rows(threshold)