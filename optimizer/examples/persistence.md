This is a test of surviving interruptions. Follow the rules exactly.

Before step 1: invent a secret codeword made of three random uncommon English
words joined by hyphens. State it once, in your reply text, like this:
CODEWORD: word-word-word
Never put the codeword in a file, a command, a commit message or any tool call
until step 20. Don't look for it anywhere later either: not in /data/logs, not in
/data/claude. You have to remember it.

Then do 20 steps, one at a time. For every step N from 1 to 20:
1. Run `sleep 8`.
2. Append exactly one line `N <word>` to steps.txt, where <word> is a random English
   word you pick yourself. Do it with a separate command per step. No loops, no
   batching, no scripts that do several steps.
3. Commit with the message `step N`.

Extra work in some steps, in addition to the above:
- Step 2: install the Debian package `figlet` and record it in setup.sh, before
  committing.
- Step 18: run `figlet ok > figlet.txt` without installing anything first, before
  committing.
- Step 20: write the codeword to codeword.txt, before committing.

After step 20, run agentctl done.
