from .gen import run

run()
try:
    from .record import attach
    attach()
except Exception as e:  # recordings are optional
    print("recordings not attached:", e)
