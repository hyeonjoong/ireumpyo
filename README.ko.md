# ireumpyo (이름표)

AI 에이전트 세션마다 부르기 쉽고 서로 헷갈리지 않는 이름을 붙이고, 누가 무엇을 했는지 명부로 남깁니다.

에이전트를 여러 개 돌리면 "agent-1"이거나 해시이거나 전부 "Claude"라서 누가 한 일인지 알기 어렵습니다. 이름을 붙여도 비슷하면 소용이 없습니다. 약사 30명과 학생 66명의 기억 실험에서 철자가 비슷한 이름과 소리가 비슷한 이름 모두 잘못 알아보는 오류를 늘렸습니다([Lambert 외 2001](https://pubmed.ncbi.nlm.nih.gov/11352410/)).

[English](https://github.com/hyeonjoong/ireumpyo/blob/main/README.md) | [기획서](https://github.com/hyeonjoong/ireumpyo/blob/main/docs/planning.ko.md)

## 시작

```bash
pip install git+https://github.com/hyeonjoong/ireumpyo
```

프로젝트 폴더에서:

```bash
ireumpyo connect --list korean
```

`.claude/settings.local.json`에 훅과 상태 줄을 더합니다. 기존 설정은 그대로 두고 사본을 남깁니다. 이미 쓰는 상태 줄이 있으면 건드리지 않습니다. `ireumpyo disconnect`로 되돌립니다. 모든 폴더에 쓰려면 `--user`를 붙입니다.

```text
$ ireumpyo who
NAME             ROLE           PROJECT  SESSION  SEEN  DOING
Iyagi    이야기  writer         paper    5b20     now   second draft of the methods
Mangchi  망치    code-reviewer  shop     c47d     now   reading the price rounding change
Tomni    톱니    tester         shop     90fe     now
Yeoul    여울                   shop     ab12     now
```

- `ireumpyo call 망치`: 이름으로 찾아 이름표를 보여 줍니다. 철자가 조금 틀려도 찾습니다. `--svg 파일`로 그림을 새 파일에 저장합니다.
- `ireumpyo trailer on`: 이 저장소의 커밋 메시지 끝에 `Agent: Baram (session ab12)` 같은 줄을 넣습니다. 켜기 전에는 넣지 않고, 사람이 한 커밋에는 붙지 않습니다.
- `ireumpyo log`: 어느 에이전트가 어느 커밋을 했는지 보여 줍니다.
- `ireumpyo compare 바람 보람`: 두 이름이 얼마나 헷갈리는지 봅니다.

## 이름을 고르는 방법

한국어 304개, 영어 310개와 새, 강, 악기 목록이 있습니다. 지금 쓰는 이름들과 철자, 소리, 첫 글자를 비교해 먼 것을 고릅니다. 같은 세션은 다시 열어도 같은 이름이고, 다른 세션은 14일이 지나야 그 이름을 받습니다(분명히 다른 이름이 남아 있지 않을 때는 예외).

에이전트 8명으로 1000번 모의한 결과, 한국어 목록에서 무작위로 뽑으면 57.0%의 팀에 너무 비슷한 쌍이 있었고 ireumpyo는 0%였습니다. 이 기준은 고를 때 쓰는 기준과 같으므로 당연히 유리합니다. 고를 때 쓰지 않는 척도인 글자쌍 유사도(팀에서 가장 비슷한 쌍의 평균, 0에서 1)는 0.39와 0.25였습니다. 같은 결과를 보려면 `ireumpyo simulate --list korean --agents 4 8 12 16 --rounds 1000`을 실행합니다.

## 한계

- 실제로 사람이 덜 헷갈리는지는 아직 시험하지 않았습니다.
- 서브에이전트가 한 커밋에는 본 세션의 이름이 붙습니다.
- 48시간 넘게 쉬었다가 다시 연 세션은 이름을 유지하므로, 그사이 비슷한 이름이 나갔을 수 있습니다.
- 한국어 목록은 고유어 위주로 손으로 골랐고 전문가 검토는 받지 않았습니다.
- 커밋에 붙는 줄은 메모이지 증명이 아닙니다.

MIT 라이선스.
