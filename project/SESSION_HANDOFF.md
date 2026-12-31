# Session handoff

PROJECT NAME: SpendLens
CURRENT DEVELOPMENT PHASE: clean-up and the complete-app brief are both built; see SPENDLENS_PROGRESS.md; waiting for the owner
LAST SUCCESSFULLY COMPLETED TASK: analytics, alerts, bill details, testing report (branch `claude/keen-gates-abrugh`, draft PR 3)
CURRENT TASK: none that can be done without the owner, see TASK_TRACKER.md
LAST TEST RESULTS: TESTING_STATUS.md
CURRENT ERRORS: live API down (`bad auth` from Atlas), not caused by this branch
GITHUB STATUS: branch `cleanup-2026-12` pushed, draft PR https://github.com/anirudhhhhdev/spendlens/pull/2. Push to the old-name URL (`anirudhleetcode-max/spendlens`); the new name is refused by the session's git proxy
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
