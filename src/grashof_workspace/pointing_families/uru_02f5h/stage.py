"""H-stage entry points in the through-02G campaign."""

def stage(stage_id,destination,context):
    if stage_id=="H1":
        from . import transfer as task
    elif stage_id=="H2":
        from . import prepared as task
    else:
        from . import timings as task
    return task.run(destination,context)

def verify(stage_id,destination,context):
    if stage_id=="H1":
        from . import transfer as task
    elif stage_id=="H2":
        from . import prepared as task
    else:
        from . import timings as task
    return task.verify(destination,context)
