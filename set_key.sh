#!/bin/zsh
# Asks for your Anthropic API key and saves it to .env next to this script.
# Typing is hidden: nothing shows while you type or paste. Press Enter when done.
cd "${0:A:h}"
read -rs "k?Type or paste your Anthropic API key, then press Enter: "
echo
if [[ -z "$k" ]]; then echo "No key entered. Nothing saved."; exit 1; fi
printf 'ANTHROPIC_API_KEY=%s\n' "$k" > .env
chmod 600 .env
unset k
echo "Saved."
