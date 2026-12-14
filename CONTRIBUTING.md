# 기여 방법

기능 브랜치에서 변경하고 재현 단계와 수정 전후 결과를 적어 주세요.
Python 3.11 이상에서 `python -m pip install -r requirements.lock.txt pytest` 후
`python -m pytest -ra`로 검사합니다. Qt 테스트는 offscreen과 임시 프로필을 사용합니다.
실제 사용자 파일, 경로, 세션, 인증 정보는 커밋하지 마세요. 빌드 절차는 [릴리스 안내](docs/RELEASING.md)를 참고하세요.
