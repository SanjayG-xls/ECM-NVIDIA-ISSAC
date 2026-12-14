"""One observation-only policy instance per chamber-service episode."""

from stage4.controller import ChamberCleaner, State
from stage5.controller import WaferInstaller
from stage6.left_push import LeftPushCloser


class ChamberServiceTail:
    """Use after Stage 3, or attach at a verified Stage 4 handoff."""

    def __init__(self, *, cleaning_complete=False):
        self.controllers = {4: ChamberCleaner(), 5: WaferInstaller(), 6: LeftPushCloser()}
        self.stage = 5 if cleaning_complete else 4
        self.last_phase = None

    @property
    def controller(self):
        return self.controllers[self.stage]

    @property
    def failure(self):
        return self.controller.failure

    @property
    def done(self):
        return self.stage == 6 and self.controller.done

    def step(self, obs):
        controller = self.controller
        command = controller.step(obs)
        state = getattr(controller, "state", None)
        phase = (self.stage, state.name if state is not None else None, getattr(controller, "phase", None))
        if phase != self.last_phase:
            print(f"Tail transition: stage={phase[0]} state={phase[1]} phase={phase[2]}", flush=True)
            self.last_phase = phase
        if self.stage == 4:
            if controller.done and controller.state == State.COMPLETE and not controller.failure:
                self.stage = 5
        elif self.stage == 5 and controller.done and not controller.failure:
            self.stage = 6
        return command
