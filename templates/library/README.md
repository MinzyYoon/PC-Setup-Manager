# 00_Library

여러 프로젝트에서 반복해서 쓰는 자산을 모아 두는 누적 라이브러리입니다.
PC Setup Manager는 이 폴더만 만들고, 안의 구성은 자유롭게 정하면 됩니다.

- 생성일: {date}
- 연도나 프로젝트가 바뀌어도 이 경로를 계속 씁니다. (PC Setup Manager 설정의 Library 경로)
- 회사 PC에는 연결하거나 복사하지 않습니다.

## 언리얼 플러그인으로 쓰기 (예시)

라이브러리를 언리얼 플러그인 형태로 두면 여러 프로젝트에서 그대로 불러올 수 있습니다.

```
00_Library/
  MyLibrary/              ← 플러그인 폴더
    MyLibrary.uplugin
    Content/              ← 텍스처, 머티리얼, 나이아가라 등
    Source/               ← C++ 코드가 있을 때만
    Shaders/              ← .usf/.ush가 있을 때만
```

프로젝트에서 불러오는 방법 (둘 중 하나):

1. 프로젝트의 `.uproject`에 라이브러리 경로를 추가 (복사 없이 여러 프로젝트가 같은 플러그인을 공유)
   ```json
   "AdditionalPluginDirectories": [ "D:/2026/02_Projects/00_Library" ]
   ```
2. 프로젝트의 `Plugins` 폴더 안에 플러그인 폴더를 복사하거나 바로가기(정션) 연결

엔진 버전이 바뀌면 C++ 코드가 있는 플러그인은 다시 빌드해야 합니다. 대용량 텍스처·메시는 Git LFS나 별도 백업을 쓰세요.
