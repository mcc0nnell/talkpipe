# TalkPipe + Jupyter collaboration experiment

Recovered from the November 24 local proof, with unchanged scripts and fresh synthetic verification. TalkPipe source reference: 1b40f4c73a27a6ffb72f4715f5768c7cb12f3ffd (1.0.0b5). This is an isolated experiment, not part of TalkPipe's runtime package.

A real Jupyter kernel executes a fixed TalkPipe pipeline against two fixture messages. A separate proof replicates the executed notebook through YNotebook, preserves its output and cell identity, attaches fixture chat to the result cell, exchanges concurrent CRDT updates between two in-process chat replicas, then reloads the converged chat state.

## Reproduction

Use two separate local Python environments with the versions in requirements-notebook.txt and requirements-collaboration.txt. Register the notebook environment's kernel using `python -m ipykernel install --sys-prefix --name talkpipe-proof`. From this directory in a disposable copy, run `python run_notebook.py` in the notebook environment, then `python collaboration_proof.py` in the collaboration environment. The scripts generate notebook and chat files locally. No model provider is needed.

Fresh verification on Butcher on November 30: three executed code cells, two exact structured records, preserved output, stable cell attachment, fixture identities, three converged messages and successful chat reload. Both scripts matched the original files byte-for-byte. SHA256SUMS covers the scripts, version lists and fresh result summaries; the notebook digest in the summary refers to that run's generated notebook, not a committed notebook. Generated notebooks/chat are deliberately not included. The notebook uses a local TCP kernel without transport encryption; this is not a deployment or isolation recipe. No live multi-user browser or Atlas integration was tested. Existing environments were reused; full TalkPipe tests, clean install, Ruff and mypy gates remain outstanding.
