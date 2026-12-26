# Session handoff

PROJECT NAME: SpendLens
CURRENT DEVELOPMENT PHASE: 2 of 9 (demo account), see PROJECT_MASTER_PLAN.md
LAST SUCCESSFULLY COMPLETED TASK: A10 API, commit cad00d4
CURRENT TASK: A1/A2
LAST TEST RESULTS: 176 backend tests pass (TESTING_STATUS.md)
CURRENT ERRORS: none
GITHUB STATUS: branch `cleanup-2026-12` pushed. Push to the old-name URL (`anirudhleetcode-max/spendlens`); the new name is refused by the session's git proxy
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
