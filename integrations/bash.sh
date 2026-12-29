# YouCli AI completion for Bash.
# Source this file from ~/.bashrc, or run: youcli init --install-shell bash

_youcli_complete_bash() {
    local raw first cpos head_part
    raw=$(youcli complete --shell bash "--line=$READLINE_LINE" "--cursor=$READLINE_POINT" --cursor-unit=byte --emit-cursor 2>/dev/null)
    if [ $? -ne 0 ] || [ -z "$raw" ]; then
        return 0
    fi
    first=${raw%%$'\n'*}
    first=${first%$'\r'}
    if [ -z "$first" ] || [ "$first" = "$READLINE_LINE" ]; then
        return 0
    fi
    cpos=${raw##*$'\n'}
    cpos=${cpos%$'\r'}
    case "$cpos" in
        ''|*[!0-9]*) cpos=${#first} ;;
    esac
    if [ "$cpos" -gt "${#first}" ]; then
        cpos=${#first}
    fi
    # Slice in characters first, then compute byte length for READLINE_POINT.
    head_part=${first:0:cpos}
    local LC_ALL=C
    READLINE_LINE=$first
    READLINE_POINT=${#head_part}
}

bind -x '"\C-g":_youcli_complete_bash'
bind -x '"\C-x\C-a":_youcli_complete_bash'
