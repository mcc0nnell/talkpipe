import asyncio, json
from pathlib import Path
import nbformat
from jupyter_ydoc import YNotebook
from jupyterlab_chat.ychat import YChat
from jupyterlab_chat.models import User, NewMessage, NotebookAttachment, NotebookAttachmentCell

async def main():
    p = Path(__file__).parent
    original = nbformat.read(p/"room.executed.ipynb", as_version=4)
    a,b=YNotebook(),YNotebook()
    a.set(dict(original))
    b.ydoc.apply_update(a.ydoc.get_update())
    replica = nbformat.from_dict(b.get())
    nbformat.validate(replica)
    source = next(c for c in original.cells if c.id == "talkpipe-result")
    target = next(c for c in replica.cells if c.id == "talkpipe-result")
    assert source.outputs == target.outputs and target.execution_count == source.execution_count
    c,d=YChat(),YChat()
    c.set_user(User(username="human",name="Human"))
    c.set_user(User(username="workflow",name="TalkPipe workflow",bot=True))
    c.set_id("talkpipe-proof")
    c.set_metadata("notebook_id","room")
    await asyncio.sleep(0)
    attachment=c.set_attachment(NotebookAttachment(value="room.executed.ipynb",cells=[NotebookAttachmentCell(id="talkpipe-result",input_type="code")]))
    mid=c.add_message(NewMessage(body="Please review the structured room messages.",sender="human"),trigger_actions=[])
    await asyncio.sleep(0)
    msg=c.get_message(mid)
    msg.attachments=[attachment]
    c.update_message(msg)
    await asyncio.sleep(0)
    d.ydoc.apply_update(c.ydoc.get_update())
    await asyncio.sleep(0)
    assert d.get_attachments()[attachment].cells[0].id == target.id
    assert d.get_user("workflow").bot is True
    c.add_message(NewMessage(body="Input confirmed.",sender="human"),trigger_actions=[])
    d.add_message(NewMessage(body="Deterministic workflow produced two records (fixture).",sender="workflow"),trigger_actions=[])
    await asyncio.sleep(0)
    cu=c.ydoc.get_update(d.ydoc.get_state())
    du=d.ydoc.get_update(c.ydoc.get_state())
    c.ydoc.apply_update(du); d.ydoc.apply_update(cu)
    await asyncio.sleep(0)
    assert len(c.get_messages()) == len(d.get_messages()) == 3
    assert [m.id for m in c.get_messages()] == [m.id for m in d.get_messages()]
    (p/"room.chat").write_text(c.get())
    e=YChat(); e.set(c.get()); await asyncio.sleep(0)
    assert len(e.get_messages())==3 and e.get_attachments()[attachment].cells[0].id==target.id
    nbformat.write(replica,p/"room.replica.ipynb")
    print(json.dumps({"executed_notebook_replication":True,"output_preserved":True,"cell_linked_chat":True,"human_and_workflow_fixture_identity":True,"concurrent_messages_converged":True,"chat_reload":True,"messages":3},indent=2))
asyncio.run(main())
