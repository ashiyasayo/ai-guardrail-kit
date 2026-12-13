# Shell ANSI-C Quoting (`$'...'`) 與註解單引號造成的 Parser Desync

## 發生什麼事

`shared/core/readonly_bash_rules.py` 的 `_split_safe_pipeline()` 與 `shared/core/dangerous_command_rules.py`
使用的 `shlex.shlex(..., commenters="")` 都只處理標準 POSIX 單雙引號，未處理 bash／zsh 的
ANSI-C quoting（`$'...'`，其中 `\'` 為跳脫單引號）以及未加引號的 `#` 註解。

攻擊結構：

```sh
ls $'\''; rm -rf / #'
```

- 真實 bash／zsh：`$'\''` 是一整個包含單引號字元的詞，後面的 `;` 分隔出第二條命令 `rm -rf /`，`#'` 只是註解。
- 舊版 Python 掃描器與 `shlex`：把 `$'` 後第一個 `'` 當一般開始引號、跳脫後的 `'` 當結束引號，緊接著的 `'` 又重新開啟單引號直到結尾 `#'`，導致整段 `; rm -rf / #` 被誤判為 `ls` 的單一字串參數，`is_read_only_bash()` 回傳 `True` 且 `command_is_dangerous()` 回傳 `None`。
- 類似地，`git -C /tmp reset --hard #'` 因 `shlex(..., commenters="")` 讀到註解裡的單引號拋出 `ValueError`，退回僅比對原始 regex 的保底路徑而漏判 `git -C` 全域選項。

## 正確做法

1. 唯讀白名單（`readonly_bash_rules.py`）對未加引號的 `$'`、`$`+`"`、`$(`、`${` 一律保守拒絕。
2. 危險指令規則（`dangerous_command_rules.py`）在 `shlex` 之前先執行 `_preprocess_shell_command()`：
   - 解碼未加引號的 `$'...'` 並以 `shlex.quote()` 重新包覆；
   - 略過位於詞首且未加引號的 `# ...` 註解（保留換行作為命令分隔符 `;`）；
   - 使 `_extract_command_substitution_end()` 與 `substitution_danger()` 套用同一套狀態機，避免單雙引號視角在工具與真實 shell 之間漂移。
