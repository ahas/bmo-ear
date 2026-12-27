# bmo-ear: listening to a saved voice file

## What it is

- One tool entry, `ear/listen`, answering with what is said in a voice file.
- Its argument is the path of a saved voice file on the machine the caller runs on: the message-file
  store's copy of a voice message, or any other voice file that stands where this call may read it
  (「Whose file it hears」).
- The answer is the transcript as text, in the language the installation names, Korean where it names
  none, with the device it was read on.
- The tool host places the tool and hands each call to the executable; the entry is shown to a session
  holding the `room.tools` capability. Nothing of the tool is linked into the host.
- The entry's manual, `manual.md` beside the manifest, says how it is called, what it answers and what to do
  on each refusal; the tool host hands it to a session with the entry.
- A call waits for its card as long as that takes and ends when it answers or its caller goes away, never
  on a measure of time.

## The slot it fills

The entry `listen` fills `receiver/hearing` (bmo-app-sdk's `docs/slots.md`), so whoever hears a recording
through the slot calls it by the slot's name.

## Whose file it hears

- **The named file is opened beneath the ground of the account the call acts for:** the folders the
  receiver answers for that supervisor at `GET /acting-account` — its own home, the work folder of each
  agent of its own, and the kept files, the pictures and the outbox of every room it stands in. The way
  down from one of those folders is walked by holding every folder of it and refusing a link at each
  step, so nothing outward is followed, a link laid inside one of those folders leads nowhere out, `..`
  climbs nothing, and the file judged is the file heard: what the node is handed is the place the opened
  file stands at.
- **A path beyond that ground is refused in one sentence**, `path-outside: the path is not one of the
  caller's own`, which says nothing of whether the file stands: another account's file, the machine
  owner's file and a file that is nowhere are answered alike, and so is a link standing inside the
  caller's own folder that leads out of it. A path the ground does reach answers the file's own reason:
  it does not stand, it is no file, it will not open.
- **The turn's supervisor and the job runner's marker are read from the turn first:** the run the resident
  program's place names in its `run.json` — none for a person's turn — then the call's record, then the
  environment the host handed.
- **Three hands keep the machine whole** and name a file the tool reads as it always did, with nothing
  asked of any unit: a call acting for no account (a person's own step on this machine), a run carrying
  the job runner's marker, and an account the receiver answers as the platform administrator's.
- **Nothing is spent before the ground is read, and the folders are never taken from the call's own
  words:** no card is asked and no demand laid for a file the caller may not read. Where no unit can
  answer which folders are the account's own — no turn's supervisor named, no receiver named anywhere
  the call reads, a receiver that refuses, or an answer naming no folder — the call is refused
  `ground-unknown` rather than reaching the machine.
- **The receiver is found as a placed tool finds a unit:** the call's own record names it first, then the
  environment the host handed, then `env/receiver.env` under the data root, whose values are read as
  they stand (`RECEIVER_ADDRESS`, `RECEIVER_TOKEN`). It is asked once, for the turn's supervisor, under
  the credential 「The key it calls under」 names, and what it answers is a list of folders, never a path the call offered.
- **The opening is read again here, on the standard library alone.** This repository stands on its own,
  so the rule every tool that takes a path of this machine shares is realised in this one on the same
  terms: the same ground, the same one sentence, and the same refusal of every step out of the ground.

## The key it calls under

- **The receiver and the card master are asked under ear's identity key,** `env/identity/ear.token` under
  the data root, as the bearer.
- **The card master is whatever fills the slot `agency/cards`** (`relations.toml` asks the rights), read
  before each request. Where nothing does, no card is asked for and no wait begins or goes on; a demand
  already in the ledger stays there, and nothing is said of it. It is asked under the key alone.
- **A `401` or `403` of the receiver to the key is asked once more under `RECEIVER_TOKEN`** where one is
  named, and that answer stands. The retry is said once in the log, with no credential in the line. Where
  no key stands, the receiver is asked under that token.

## Where it listens

- The speech model runs on a GPU node of the card pool, never on this machine.
- **Which node listens is the card master's to say.** Nothing in the tool or its settings names a node:
  each call asks the master for a card of the service `ear`, and the node the granted card names is the
  one the call runs on (「The card」).
- The file is carried to that node, transcribed there, and the transcript is answered back. The copy on
  the node is removed once the run ends.
- A granted node is reached through the hub console under the node's name, as the hub knows it; the
  console, the master's address and the folders under the node account's home are the installation's,
  kept in a settings file under the data root. No address, account or path of a machine stands in this
  repository.
- Carrying the file and every command on the node run through the hub console until the console ends
  them, the installation's commands as much as the transcription: nothing here ends them on time.

## The card

- The transcription is a GPU run, and a card is asked for it twice over, at the master and on the node.
- **The demand.** Every call asks the card master a demand for one card of the service `ear`, naming no
  node, with a work key of its own, `ear:listen:` and a fresh identifier, and a reference naming the
  carried file. It waits on that demand with no bound: while the master holds it in line, and while the
  master cannot be reached, the call waits and asks again. A master that no longer holds the demand,
  one restarted, is asked a new one. Once the card is granted, the call runs on the node the card
  names.
- **The demand carries a lease of 30 seconds,** and the call keeps it: from the asking until the
  give-back it reads the demand every 10 seconds, apart from its waiting and its work on the node. A
  call that dies stops reading, and the master gives its demand back once the lease has run.
- **A request to the master has no timeout.** Each one ends at the master's answer, a refused or
  broken connection, or the master gone. Its connection carries the transport's keep-alive probes, so
  a master whose machine fell silent is told from one still working on the answer. A read of a waiting
  demand is one the master holds open for a span the call names and answers then if nothing moved;
  the call asks it again, so that span paces the wait and ends nothing.
- **The demand is given back when the call ends,** however it ends: transcribed, failed on the node, or
  failed on the way to it.
- **Every demand a call holds stands in a ledger** under the data root, from its asking until it is given
  back. A call that held one stands over its entry for as long as it runs; an entry nothing stands over
  is a demand a call that died left behind, and the next call gives it back before it asks its own.
- **The node's turn.** A grant takes no card itself: on the granted node the program takes the card
  through that node's card keeper, as every occupant does. It asks the keeper's hold for a ticket
  under the service name `ear`, waits in the queue in its place, holds the card lock while the model
  loads and transcribes, and gives the ticket back when the process ends. That wait has no bound either:
  the run on the node is never ended on time.
- A service placed on no node is refused by the master (`no-place`), and a service with no place among
  the node's occupants is refused by the node's card keeper; either refusal is the answer: the tool never
  runs on the card outside its turn, never takes another occupant's name, and never moves to the CPU
  or to another machine instead.
- The card master places the service through the declaration at the repository's root, whose adapter
  installs the node's program and its environment and says whether they read, on the node the master
  names in each verb. The adapter starts no resident process: the tool's process on the node is the only
  one that holds the card.
- A CPU installation runs the program on the processor of the node its demand is granted, without the
  node's turn, and its answer names the CPU as the device. It still asks the demand, since the master
  alone says which node a call runs on. It is a choice the installation states, never something the
  tool does when a card run fails.

## What it hears with

- `faster-whisper` with the `large-v3-turbo` model, half precision on the card.
- The language is the installation's setting, `ko` where it names none.
- Voice activity is filtered and the decoder runs with a beam of five, which holds up on a room's
  recording as well as on a line spoken into a studio microphone.

## Failure, never a grey area

- Every way the tool can fail is answered as an error whose text is the reason, and the answer never
  carries an empty transcript in place of one:
  - a missing or unreadable file;
  - a file beyond the folders that are the caller's own (`path-outside`, 「Whose file it hears」);
  - a ground no unit could answer (`ground-unknown`), which asks no card;
  - a missing or unreadable settings file;
  - a node that cannot be reached, or a file that could not be carried to it;
  - a card master that places the service on no node, or refuses the demand;
  - a node's card keeper that gives the service no place on the node;
  - a run that ends on the node with an error, whose last lines are named;
  - an answer from the node that does not read.
- A master that cannot be reached, or holds the demand in line, is not a failure: the call waits.
- A run that heard no words is a success with an empty transcript: the file held no speech, and that
  is what it heard. It is not an error, and it is not silent about itself.

## The tool's side and the node's side

- This machine runs a small tool with the standard library and the tool host's Python helper, which
  the build places beside the executable: it reads whose file the call may hear, judges the named path
  against that ground, reads the settings, asks the master for the card, carries the file to the granted
  node, runs the node's command, gives the card back, and answers what came back.
- The node runs one Python program in the installation's virtual environment, where `faster-whisper`
  and its weights stand. The program loads the model only after the card is its turn's, so nothing of
  it rests on another occupant's card.
- The model's weights are fetched on the node at the first run, never from this machine.

## What it does not do

- It does not send into a room, wake a session, read a message's record, or decide what to do with a
  transcript. The caller asks for a file and reads the answer.
- It does not reach another repository's code, store or settings. The node's reach and the settings
  file are this installation's own.
