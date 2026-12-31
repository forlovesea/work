import asyncio
from step9 import run

def test_step9_without_broker(tmp_path):
    asyncio.run(run(tmp_path,aging=False))
