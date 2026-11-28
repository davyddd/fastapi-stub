"""What a process runs on start, dramatiq's worker included (`dramatiq config.entrypoints.dramatiq.startup`)
and every other entrypoint first.

On import the broker is configured (`config.py` next to this), every task module is imported and
its actors prepared, and the logging handlers are set up. The broker and the facade are declared
in `config.py`, which is what an application imports to send a task.
"""

from config.entrypoints.dramatiq.config import broker, dramatiq_facade_impl
from config.logging.configure import configure_logging_handlers

dramatiq_facade_impl.setup_tasks()

configure_logging_handlers()

__all__ = ('broker', 'dramatiq_facade_impl')
