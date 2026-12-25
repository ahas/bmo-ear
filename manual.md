# ear/listen

Transcribes one saved voice file on a GPU node and answers with what was said.

    bmo use ear/listen --json '{"path": "<absolute path of the voice file>"}'

- `path` (required): the absolute path of a readable voice file on this machine, such as the saved copy a voice
  message's note names. Where you act for an account that is not the platform administrator's, the file stands in
  a folder that is yours: your own home, your own work folder, or a room you stand in. A file of somebody else is
  refused, and the refusal says nothing of whether it stands.

The call waits for a card on a node, with no time limit, then transcribes the file there.

The answer is JSON: `transcript` (what was said; empty when the file holds no speech), `language` (the language
it was heard in), `duration` (the recording's length in seconds, or null) and `device` (`cuda` or `cpu`).

An answer with `isError: true` is a refusal and its text says why.

| Refusal | What to do |
|---|---|
| `the call names no voice file path`, `... is not absolute` | Call again with the file's absolute path. |
| `the voice file <path> does not stand`, `... is not a file`, `... cannot be read` | Check the path from the message's note and call again with the right one. |
| `path-outside: the path is not one of the caller's own` | The file stands outside the folders that are yours. Have its owner move it into one of yours, or ask them to read it themselves. |
| `ground-unknown: ...` | No unit answered which folders are yours, and no card was asked for. Report the sentence; do not retry. |
| `the node could not transcribe the file: ...` | The file is not a sound the model can read. Say so; do not retry. |
| `nothing fills agency/cards, so no card can be asked for`, `the card master places the service ear on no node`, `the node's card keeper gave the service no place` | No node can listen now. Say so and report the sentence. |
| `the card master refused the demand ...`, `<node>: ...`, `the node's transcription ended with ...`, `the node answered nothing that reads as a transcript` | Try once more; if it fails again, report the sentence. |
| `this installation's settings do not read: ...` | The tool is not set up here. Report the sentence to the owner. |
