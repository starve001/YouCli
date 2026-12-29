# YouCli AI completion for Zsh.
# Source this file from ~/.zshrc, or run: youcli init --install-shell zsh

_youcli_complete_zsh() {
    local raw first cpos
    raw=$(youcli complete --shell zsh "--line=$BUFFER" "--cursor=$CURSOR" --emit-cursor 2>/dev/null)
    if [ $? -eq 0 ] && [ -n "$raw" ]; then
        first="${raw%%$'\n'*}"
        if [ -n "$first" ] && [ "$first" != "$BUFFER" ]; then
            cpos="${raw##*$'\n'}"
            if [[ "$cpos" != <-> ]]; then
                cpos=${#first}
            fi
            BUFFER="$first"
            CURSOR=$cpos
            if (( CURSOR > ${#BUFFER} )); then
                CURSOR=${#BUFFER}
            fi
        fi
    fi
    zle redisplay
}

zle -N _youcli_complete_zsh
bindkey '^G' _youcli_complete_zsh
bindkey '^X^A' _youcli_complete_zsh
