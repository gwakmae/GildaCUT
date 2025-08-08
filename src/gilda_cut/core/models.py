from dataclasses import dataclass

@dataclass
class AnalyzedFile:
    """분석된 단일 파일의 정보를 담는 데이터 클래스"""
    file_path: str
    line_count: int
    complexity: int
    dependents_count: int # 이 파일을 import하는 다른 파일의 수 (영향력)

    def calculate_priority_score(self) -> float:
        """
        리팩토링 우선순위 점수를 계산합니다.
        영향력(dependents_count)이 0일 때 점수가 0이 되는 것을 방지하기 위해 +1을 합니다.
        """
        return self.line_count * self.complexity * (self.dependents_count + 1)