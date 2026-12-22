# Episode 1 · Follow a result through review

[Watch the approved edition](../../../../../../docs/video/scp-episode-1.mp4) · [Chapters](../../../../../../docs/video/scp-episode-1.chapters.txt) · [Captions](../../../../../../docs/video/captions/scp-episode-1.en.srt)

The project owner approved the 13:30 recording on December 22, 2026. The SCP Workbench Reporting and Media Agent prepared the scripted conversation. A new render starts with the status **Human-guided · Final human review is ongoing**.

## Adapt the example

[episode.json](episode.json) contains 106 cues in nine chapters. Each spoken cue pairs a caption with the words the voice reads. The sequence field gives the fraction of a cue at which the next view appears. [cards.json](cards.json) provides the titles and prompts. [clips.json](clips.json) pairs seven editor recordings with labels and timed highlights.

The production workspace holds the original media. [SHA256SUMS](SHA256SUMS) lists the files relative to that workspace. To reproduce the cut, supply the folder containing `assets/` to the [video renderer](../../README.md). For a new project, use fresh captures and narration, update the references and check the timing against the new audio.

> Use the Episode 1 dialogue as a template. Show me the question, the dashboard action, the relevant line in each file and the evidence behind the answer. List the media I need for my own example.
