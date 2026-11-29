import logging
import time

from app.jobs import claim_next_job, recover_stale_jobs, run_index_job

POLL_SECONDS = 2

logger = logging.getLogger("app")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    recovered = recover_stale_jobs()
    logger.info("worker started (%s stale jobs recovered)", recovered)
    try:
        while True:
            job_id = claim_next_job()
            if job_id is None:
                time.sleep(POLL_SECONDS)
                continue
            logger.info("job %s: started", job_id)
            run_index_job(job_id)
            logger.info("job %s: finished", job_id)
    except KeyboardInterrupt:
        logger.info("worker stopped")


if __name__ == "__main__":
    main()