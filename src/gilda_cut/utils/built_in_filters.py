# ==============================================================================
# GildaCut의 필터링 규칙 - 다중 언어 지원 버전
# ==============================================================================

# 분석할 대상이 되는 소스 코드 확장자 목록 (Whitelist 방식)
TARGET_SOURCE_CODE_EXTENSIONS = {
    # Python
    ".py",
    # C#
    ".cs",
    # Blazor / Razor
    ".razor",
    # Web
    ".html",
    ".css",
    ".js",
    ".ts",
    # 기타 설정 및 스크립트
    ".xaml",
    ".sh",
    ".bat",
    ".ps1",
}

# 무조건 제외할 디렉토리 이름 목록 (Blacklist)
EXCLUDED_DIRS = {
    # 빌드 및 의존성 관련
    "node_modules", "venv", ".venv", "env", ".env", "bin", "obj", "dist",
    "build", "target", "out", "publish", "packages", ".nuget", "vendor",
    "App_Data", 
    # ✨ "wwwroot"는 Blazor 프로젝트의 JS/CSS 분석을 위해 제외 목록에서 제거되었습니다.

    # 버전 관리 및 IDE 설정
    ".git", ".svn", ".hg", ".idea", ".vscode", ".vs",

    # 파이썬 캐시
    "__pycache__", ".pytest_cache", ".mypy_cache", ".tox",
}

# 특정 이름으로 '끝나는' 디렉토리 제외
EXCLUDED_DIR_SUFFIXES = {
    ".egg-info",
    "Migrations", # C# EF Core 마이그레이션 폴더
}

# 이름이 정확히 일치하는 파일 제외
EXCLUDED_FILENAMES = {
    ".python-version",
    "Dockerfile",
}

# 파일 이름이 특정 패턴으로 끝나는 경우 제외
EXCLUDED_SUFFIXES = {
    # 자동 생성된 C# 파일
    ".designer.cs",
    ".g.cs",
    ".g.i.cs",
    ".Designer.cs", # C# 마이그레이션 파일

    # 프로젝트 파일
    ".csproj",
    ".sln",
    ".csproj.user",

    # 미니파이드(Minified) 웹 파일
    ".min.js",
    ".min.css",
}