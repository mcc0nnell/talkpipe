from pathlib import Path
import json, hashlib, sys
import nbformat as nb
from nbclient import NotebookClient

root = Path(__file__).parent.resolve()
cells = [
    nb.v4.new_markdown_cell("# Shared research room\nA human supplies fixture messages; a TalkPipe workflow structures them; a result can be reviewed against a stable notebook cell.", id="room-intro"),
    nb.v4.new_code_cell("from talkpipe.chatterlang import compiler\nmessages = ['Human: Review the draft.', 'Reviewer: Verify the figures.']\nnormalize = compiler.compile('| toDict[field_list=\"_:text\"]').as_function(single_in=True, single_out=True)", id="room-input"),
    nb.v4.new_code_cell("records = [normalize(message) for message in messages]\nassert records == [{'text': message} for message in messages]\nrecords", id="talkpipe-result"),
    nb.v4.new_code_cell("import json\nprint(json.dumps(records, sort_keys=True))", id="review-evidence"),
]
notebook = nb.v4.new_notebook(cells=cells, metadata={"kernelspec":{"display_name":"TalkPipe proof","language":"python","name":"talkpipe-proof"}})
nb.validate(notebook)
nb.write(notebook, root / "room.ipynb")
executed = NotebookClient(notebook, timeout=30, kernel_name="talkpipe-proof", resources={"metadata":{"path":str(root)}}).execute()
nb.validate(executed)
nb.write(executed, root / "room.executed.ipynb")
result = json.loads(executed.cells[-1].outputs[0].text)
assert result == [{"text":"Human: Review the draft."},{"text":"Reviewer: Verify the figures."}]
assert all(c.execution_count is not None for c in executed.cells if c.cell_type == "code")
assert not any(o.output_type == "error" for c in executed.cells if c.cell_type == "code" for o in c.outputs)
print(json.dumps({"kernel_execution":True,"talkpipe_pipeline":True,"executed_code_cells":3,"records":result,"cell_id":"talkpipe-result","executed_sha256":hashlib.sha256((root/"room.executed.ipynb").read_bytes()).hexdigest()},indent=2))
