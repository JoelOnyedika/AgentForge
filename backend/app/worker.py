"""Runs queued jobs. Start with: python -m app.worker"""
import time
from datetime import timedelta
from fastapi import HTTPException
from sqlalchemy import select, update
from .db import Job, Session, User, now
from .deps import membership
from .runs import Message, execute

def work_once() -> bool:
    with Session() as s:
        stale = now() - timedelta(minutes=30)  # a worker that was killed leaves jobs "running"
        s.execute(update(Job).where(Job.status == "running", Job.created_at < stale).values(status="failed"))
        s.commit()
        job_id = s.scalar(select(Job.id).where(Job.status == "queued").order_by(Job.created_at).limit(1))
        if not job_id:
            return False
        claim = s.execute(update(Job).where(Job.id == job_id, Job.status == "queued").values(status="running"))
        s.commit()
        if claim.rowcount != 1:  # another worker took it
            return True
        j = s.get(Job, job_id)
        try:
            membership(s, j.org_id, s.get(User, j.user_id), "agent.run")  # access may have been removed since
            run = execute(s, j.org_id, j.agent_id, Message(message=j.input), j.user_id)
            j.status = "done" if run["status"] == "completed" else "failed"
            j.result = {"run_id": run["id"], "output": run["output"], "error": run["error"]}
        except HTTPException as e:
            j.status, j.result = "failed", {"error": str(e.detail)}
        except Exception as e:  # one bad job must not stop the worker
            s.rollback()
            j.status, j.result = "failed", {"error": type(e).__name__}
        s.commit()
        return True

def handler(event, context):
    """Scheduled Lambda: drain the queue while there is time left."""
    while context.get_remaining_time_in_millis() > 120_000 and work_once():
        pass

if __name__ == "__main__":
    print("Worker running. Ctrl+C to stop.")
    while True:
        if not work_once():
            time.sleep(2)
