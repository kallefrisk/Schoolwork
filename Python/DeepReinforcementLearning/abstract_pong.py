from collections import namedtuple
from enum import IntEnum
from gymnasium.spaces import Box
import numpy as np
import gymnasium as gym
import ale_py

from random_serve_pong import RandomServePong

gym.register_envs(ale_py)


def create_abstract_pong(render_mode=None, random_serve=True):
    env = gym.make("PongNoFrameskip-v4", render_mode=render_mode)
    if random_serve:
        env = RandomServePong(env)
    env = AbstractPong(env)
    return env


class PongAction(IntEnum):
    NOOP = 0
    FIRE = 1
    RIGHT = 2
    LEFT = 3
    RIGHTFIRE = 4
    LEFTFIRE = 5


class AbstractPong(gym.Wrapper):
    ArenaView = namedtuple("ArenaView", ["low", "high"])
    DataView = namedtuple("DataView", ["column", "color", "color_value"])
    _ARENA = ArenaView(34, -16)
    _OPP_VIEW = DataView(18, 0, 213)
    _AGENT_VIEW = DataView(141, 1, 186)
    _BALL_VIEW = DataView(None, 1, 236)

    def __init__(self, env):
        super().__init__(env)
        assert env.spec.id == "PongNoFrameskip-v4"
        self.env = env
        self.frame_skip = 4
        self.observation_space = Box(
            low=np.zeros((4, 4), dtype=np.int64),
            high=np.tile((210, 210, 210, 160), (4, 1)),
            dtype=np.int64,
        )
        self.framebuf = None
        self.posbuf = np.zeros((4, 4), dtype=np.float32)

    def reset(self):
        self.posbuf[:] = 0
        self.framebuf, info = self.env.reset()
        # Random starts
        noops = np.random.randint(1, 31)
        for _ in range(noops):
            self.framebuf, _, _, _, info = self.env.step(PongAction.NOOP)
        self.posbuf[-1] = self._get_positions()
        return self._get_obs(), info

    def step(self, action: PongAction):
        rew = 0
        for _ in range(self.frame_skip):
            self.framebuf, r, terminated, truncated, info = self.env.step(action)
            rew += r
            if terminated or truncated:
                break
        self.posbuf[:3] = self.posbuf[1:]
        self.posbuf[-1] = self._get_positions()
        return self._get_obs(), rew, terminated, truncated, {}

    def _arena_slice(self):
        return self.framebuf[self._ARENA.low : self._ARENA.high]

    def _paddle_slice(self, view: DataView):
        return self._arena_slice()[:, view.column, view.color]

    def _paddle_pos(self, view: DataView) -> int:
        slice = self._paddle_slice(view)
        if slice[0] == view.color_value:
            idx = np.argmax(slice != view.color_value) - 8 + self._ARENA.low
        else:
            idx = np.argmax(slice == view.color_value)
            if idx == 0:
                return idx
            else:
                idx += 8 + self._ARENA.low
        return idx

    def _ball_pos(self):
        arena = self._arena_slice()[:, :, self._BALL_VIEW.color]
        idx = np.argmax(arena == self._BALL_VIEW.color_value)
        if idx == 0:
            return 0, 0
        row = idx // 160
        column = idx - row * 160
        return row + self._ARENA.low + 1, column

    def _get_positions(self):
        agent_pos = self._paddle_pos(self._AGENT_VIEW)
        opp_pos = self._paddle_pos(self._OPP_VIEW)
        ball_pos = self._ball_pos()
        positions = np.array([agent_pos, opp_pos, *ball_pos])
        return positions

    def _get_obs(self):
        return np.array(self.posbuf)