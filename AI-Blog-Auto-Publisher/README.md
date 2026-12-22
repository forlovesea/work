# Blog Studio · AI Blog Auto Publisher

[최신 사진형 블로그 사용법](NAVER_STYLE.md) · [소개형](blog_samples/review/article.html) · [일기형](blog_samples/diary/article.html)


Windows 10/11 x64용 한국어 블로그 초안 제작기입니다. Python 3.10.11로 개발했습니다.

## 빠른 시작

1. 프로젝트 루트의 run.cmd를 두 번 클릭합니다. 또는 dist\BlogStudio\BlogStudio.exe를 실행합니다. EXE와 _internal을 한 폴더에 유지하세요. 별도의 Python 설치가 필요 없습니다.
2. 상단 DEMO 표시를 확인합니다. 수동 모드 → 검색어를 비워 두고 뉴스 수집 → 기사 선택 → 선택 기사로 작성 순으로 진행합니다.
3. 콘텐츠 관리에서 글을 두 번 클릭합니다. 폴더 버튼으로 HTML, DOCX, TXT, PNG, JSON을 확인합니다.
4. 자동 모드 → 즉시 실행으로 다음 샘플을 작성합니다. 해당 분류의 가상 기사 12건을 모두 사용하면 중복 방지로 보류됩니다. 샘플은 공개용이 아닙니다.

이미지는 직접 선택한 사진과 분류별 Unsplash 예시 사진을 사용합니다. 외부 이미지 생성 요청과 이미지 과금은 없습니다. 실서비스 텍스트 작성·추천·검증은 OpenAI API 요금이 발생할 수 있습니다. 사용자가 검토하고 직접 발행합니다.

## 소스 설치 및 검증

Python 3.10.11 x64가 PATH에 등록된 환경의 명령 프롬프트에서 실행합니다.

~~~bat
python -V
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m unittest -v
python main.py
~~~

빌드는 같은 환경에서 build.cmd를 실행합니다. PyInstaller가 dist\BlogStudio를 다시 만드므로 생성 결과나 사용자 파일을 그 안에 넣지 마세요. 실행 파일은 서명되지 않았습니다.

- [사용자 매뉴얼](MANUAL.md)
- [API 및 메일 설정](API.md)
- [설계와 점검 결과](ARCHITECTURE.md)