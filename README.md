# Questa Visualizer Script Generator (`vis_gen`)

## 개요
`vis_gen`은 Xilinx Vivado 프로젝트에서 Siemens Questa Advanced Simulator를 위한 시뮬레이션 스크립트를 자동 생성하고 개선해 주는 Python 유틸리티 스크립트입니다.

Vivado에서 기본으로 제공하는 GUI 종속적이거나 경로가 고정된(하드코딩된) 시뮬레이션 스크립트를 직접 다루는 대신, `vis_gen`은 Vivado 프로젝트(`.xpr`)를 분석하여 이식성이 뛰어난 배치(`.bat`) 및 셸(`.sh`) 스크립트를 자동으로 생성합니다. 이 스크립트들은 3단계(Compile, Elaborate, Simulate) 및 1단계(qrun) 논리 흐름에서 Siemens Questa의 `Visualizer` 및 `qrun` 흐름을 원활하게 통합합니다.

## 주요 기능
- **설정 없는 완벽한 이식성(Zero Configuration Portability)**: Questa 실행 파일의 절대 경로를 하드코딩하지 않고, 시스템 환경 변수(PATH)를 자동으로 참조합니다. 이 폴더를 복사해서 어떤 Vivado 프로젝트에든 붙여 넣고 바로 실행할 수 있습니다.
- **크로스 플랫폼 지원**: Windows(`.bat`)와 Linux(`.sh`) 환경 모두에 맞춘 실행 스크립트를 자동으로 생성합니다.
- **다양한 시뮬레이션 모드 지원**:
  - **Live Mode (실시간 모드)**: 대화형 디버깅을 위해 시뮬레이션을 직접 엽니다.
  - **Post Mode (사후 분석 모드)**: 배치(Batch) 모드로 시뮬레이션을 실행하여 Visualizer에서 사후 분석을 할 수 있는 데이터베이스 파일(`design.bin`, `qwave.db`)을 생성합니다.
  - **Classic Mode (기본 모드)**: Visualizer 연동 없이 표준 GUI 시뮬레이션 흐름을 따릅니다.
- **qrun (1-Step) 완벽 통합**: 복잡한 컴파일러 플래그, 인수(`+incdir+`, `-L`, `-sv`, `-mfcu` 등)를 지능적으로 파싱하고 라이브러리(`-work`)를 매핑하여, 표준 `qrun.f` 실행 파일 및 1단계 워크플로우를 정확하게 재구성합니다.

## 요구 사항 (Prerequisites)
- 시스템에 **Python 3.x**가 설치되어 있어야 합니다.
- **Xilinx Vivado** (`vivado` 명령어를 터미널에서 실행할 수 있도록 Vivado의 `bin` 디렉토리나 `settings64.sh` 같은 환경 변수가 시스템 PATH에 설정되어 있어야 합니다).
- **Siemens Questa Advanced Simulator** (`vsim`, `vlog`, `qrun`, `vis` 등의 명령어가 시스템 PATH를 통해 접근 가능해야 합니다).

## 설치 및 사용법
1. `vis_gen` 디렉토리 전체를 원하는 Vivado 프로젝트 폴더 최상단이나 내부 등 적절한 위치에 복사합니다.
2. `vis_gen` 디렉토리 안에서 터미널(또는 명령 프롬프트)을 엽니다.
3. 생성기 스크립트를 실행합니다:
   - **Windows**: `run_vis_gen.bat` 실행
   - **Linux**: `./run_vis_gen.sh` 실행 (실행 전 권한 부여 필요: `chmod +x run_vis_gen.sh`)

Python 스크립트(`vis_gen.py`)가 자동으로 `.xpr` 프로젝트 파일을 찾아 Vivado에 기본 타겟 시뮬레이션 파일 생성을 요청한 뒤, 프로젝트의 `sim_1/behav` 경로 내에 특화된 `questa_3step_*` 및 `questa_1step_*` 디렉토리들을 생성합니다.

생성된 시뮬레이션 디렉토리로 이동하시면 `all.bat`, `qrun.bat`, `visualizer.bat`, `clean.bat` 등의 실행 스크립트들을 확인하고 바로 사용하실 수 있습니다!
