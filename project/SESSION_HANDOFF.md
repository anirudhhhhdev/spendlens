# Session handoff

PROJECT NAME: SpendLens
CURRENT DEVELOPMENT PHASE: finished and live; see SPENDLENS_PROGRESS.md
LAST SUCCESSFULLY COMPLETED TASK: live test on 2027-01-01, filter fix, budget forecast from day 5
CURRENT TASK: none that can be done without the owner, see TASK_TRACKER.md
LAST TEST RESULTS: TESTING_STATUS.md
CURRENT ERRORS: none on the live site except the cleared filter that can come back, fixed on the open branch
GITHUB STATUS: work branch `claude/keen-gates-abrugh`. Push to the old-name URL (`anirudhleetcode-max/spendlens`); the new name is refused by the session's git proxy
VERCEL / RENDER / DATABASE STATUS: DEPLOYMENT_STATUS.md
BLOCKING ISSUES: BLOCKERS.md
NEXT EXACT ACTION: first item of NEXT_ACTIONS.md

A new container has no MongoDB. To get one (host already allowed in the `spendlens` environment):

    mkdir -p /opt/mongo /data/db && cd /opt/mongo
    curl -sSfL -o m.tgz https://fastdl.mongodb.org/linux/mongodb-linux-x86_64-ubuntu2404-8.0.4.tgz && tar xzf m.tgz
    cp mongodb-linux*/bin/mongod /usr/local/bin/
    mongod --dbpath /data/db --bind_ip 127.0.0.1 --fork --logpath /var/log/mongod.log
    pip install -r backend/requirements-dev.txt ; (cd frontend && npm ci)
    python -m experiments.datasets download sroie        # also sroie_train, cord

Browser journeys in the container: `CHROMIUM=/opt/pw-browsers/chromium bash e2e/run_e2e.sh`.
