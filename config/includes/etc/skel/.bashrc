# PumpOS shell settings
case $- in *i*) ;; *) return ;; esac
HISTCONTROL=ignoreboth
HISTSIZE=5000
shopt -s histappend checkwinsize
PS1='\[\e[38;2;102;255;153m\]\u\[\e[38;2;145;150;161m\] \w \[\e[38;2;102;255;153m\]❯\[\e[0m\] '
case $TERM in xterm*) PS1="\[\e]0;\w\a\]$PS1" ;; esac
alias ls='ls --color=auto' ll='ls -lah --color=auto' grep='grep --color=auto'
alias wagmi='pump cook' gm='pumpfetch' gn='xfce4-session-logout' dyor='pump dyor' runners='pump runners'
[ -r /usr/share/bash-completion/bash_completion ] && . /usr/share/bash-completion/bash_completion
