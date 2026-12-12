import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

from fastapi import BackgroundTasks, HTTPException

from api.moments import process_moment
from db.connection import db_session


def test_concurrent_message_writes_do_not_lock(client):
    errors = []

    def worker(index: int):
        try:
            message_id = f"msg_thread_{uuid.uuid4().hex[:8]}_{index}"
            with db_session() as conn:
                conn.execute(
                    """
                    INSERT INTO chat_messages
                        (message_id, channel_id, author, text)
                    VALUES (?, 'ch_beach-please_general', ?, ?)
                    """,
                    (message_id, f"thread-{index}", f"mesaj {index}"),
                )
        except Exception as exc:  # pragma: no cover - doar dacă apare regresie
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)

    assert not errors, f"Erori de concurență: {errors}"


def test_process_is_atomic_under_race(client, make_moment):
    moment = make_moment()
    barrier = threading.Barrier(2)

    def worker():
        barrier.wait(timeout=5)
        try:
            return process_moment(moment["moment_id"], BackgroundTasks())["status"]
        except HTTPException as exc:
            return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker) for _ in range(2)]
        results = [future.result(timeout=10) for future in futures]

    assert set(results) == {409, "analyzing_ai"}
