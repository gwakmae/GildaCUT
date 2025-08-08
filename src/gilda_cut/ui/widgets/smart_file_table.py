import pandas as pd
from PyQt6.QtWidgets import QTableView, QAbstractItemView, QStyledItemDelegate
from PyQt6.QtCore import QAbstractTableModel, Qt
from PyQt6.QtGui import QColor
from gilda_cut.core.models import AnalyzedFile

# --- 새로운 클래스 추가 ---
class HighlightDelegate(QStyledItemDelegate):
    """
    특정 조건을 만족하는 행의 배경색을 변경하는 델리게이트
    """
    def __init__(self, parent=None):
        super().__init__(parent)
        self.threshold = 0
        self.highlight_color = QColor(255, 200, 200, 150) # 연한 빨강 (투명도 포함)

    def set_threshold(self, threshold: int):
        self.threshold = threshold

    def initStyleOption(self, option, index):
        # 기본 스타일 옵션을 먼저 초기화합니다.
        super().initStyleOption(option, index)
        
        # 모델에서 현재 행의 'Line Count' 값을 가져옵니다.
        # 'Line Count'는 2번 인덱스 컬럼입니다. (0: Score, 1: Path, 2: Lines)
        line_count_index = index.model().index(index.row(), 2)
        try:
            line_count = int(line_count_index.data())
            
            # 임계값을 초과하면 배경색을 변경합니다.
            if self.threshold > 0 and line_count > self.threshold:
                option.backgroundBrush = self.highlight_color
        except (ValueError, TypeError):
            pass


class FileTableModel(QAbstractTableModel):
    """Pandas DataFrame을 QTableView에 연결하기 위한 모델"""
    def __init__(self, data: pd.DataFrame):
        super().__init__()
        self._data = data

    def rowCount(self, parent=None):
        return self._data.shape[0]

    def columnCount(self, parent=None):
        return self._data.shape[1]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if index.isValid():
            if role == Qt.ItemDataRole.DisplayRole:
                return str(self._data.iloc[index.row(), index.column()])
        return None

    def headerData(self, section, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self._data.columns[section]
        return None


class SmartFileTable(QTableView):
    """분석 결과를 표시하고 정렬하는 테이블 뷰"""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSortingEnabled(True)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setWordWrap(False)
        
        # --- 델리게이트 생성 및 적용 ---
        self.highlighter = HighlightDelegate(self)
        self.setItemDelegate(self.highlighter)

        # 테이블이 생성될 때 빈 데이터 모델을 갖도록 초기화합니다.
        # 이렇게 하면 selectionModel()이 항상 유효한 객체를 반환합니다.
        self.set_data([])

    def set_data(self, analyzed_files: list[AnalyzedFile]):
        if not analyzed_files:
            # 비어있는 DataFrame으로 모델을 설정
            df = pd.DataFrame(columns=['Priority Score', 'File Path', 'Line Count', 'Complexity', 'Dependents'])
            self.setModel(FileTableModel(df))
            return

        data_list = []
        for file in analyzed_files:
            data_list.append({
                'Priority Score': f"{file.calculate_priority_score():.0f}",
                'File Path': file.file_path,
                'Line Count': file.line_count,
                'Complexity': file.complexity,
                'Dependents': file.dependents_count
            })

        df = pd.DataFrame(data_list)
        df['Priority Score'] = pd.to_numeric(df['Priority Score'])
        
        df = df[['Priority Score', 'File Path', 'Line Count', 'Complexity', 'Dependents']]
        
        model = FileTableModel(df)
        self.setModel(model)
        self.resizeColumnsToContents()
        
        self.sortByColumn(0, Qt.SortOrder.DescendingOrder)

    # --- 새로운 메서드 추가 ---
    def highlight_rows(self, threshold: int):
        """델리게이트에 임계값을 설정하고 뷰를 업데이트하여 다시 그리게 함"""
        self.highlighter.set_threshold(threshold)
        # 뷰포트를 업데이트하여 델리게이트가 다시 그려지도록 강제
        self.viewport().update()

    # --- 새로 추가된 메서드 ---
    def select_row_by_path(self, file_path_to_select: str):
        """주어진 파일 경로에 해당하는 행을 찾아 선택합니다."""
        model = self.model()
        if not model:
            return
        
        for row in range(model.rowCount()):
            # 'File Path' 컬럼은 1번 인덱스
            index = model.index(row, 1)
            path_in_table = model.data(index)
            if path_in_table == file_path_to_select:
                self.selectRow(row)
                # 해당 행이 보이도록 스크롤
                self.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtCenter)
                break