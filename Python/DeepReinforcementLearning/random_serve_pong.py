"""Atari Pong med slumpad servevinkel.

Spelet körs av samma emulator och ROM som Gymnasiums Pong. Det enda som ändras
är bollens vertikala hastighet när den servas. Rackets, motståndare, studsar,
poäng, färger och bildrutor kommer oförändrade från originalet.

Serveriktningen är originalets egen: matchens första serve går åt vänster
(motståndaren) och därefter servas bollen mot den som förlorade poängen.

    env = gym.make("PongNoFrameskip-v4", ...)
    env = RandomServePong(env)
"""

import math

import gymnasium as gym

# Adresser i Ataris RAM (0-127).
_COUNTDOWN = 11  # bildrutor kvar till serve
_BALL_X = 49
_BALL_Y = 54  # 0 när ingen boll är i spel
_Y_FRACTION = 55  # ackumulerad bråkdel av bollens y-position
_VEL_Y = 56  # heltalsdel, pixlar per bildruta, positiv nedåt
_VEL_Y_FRACTION = 57  # bråkdel i 1/256 pixel; alltid 0 i originalets Pong
_VEL_X = 58  # positiv åt vänster

# x-värden där bollen kan nudda en racket, med marginal.
_PADDLE_ZONES = (range(56, 78), range(180, 202))


class RandomServePong(gym.Wrapper, gym.utils.RecordConstructorArgs):
    """Servar i en likformigt slumpad vinkel inom +/- ``max_angle`` grader.

    0 grader är rakt åt sidan. Standardvärdet, cirka 63 grader, är två pixlar i
    höjdled per pixel i sidled: den brantaste vinkel som är vanlig efter en
    racketträff i originalet (som själv alltid servar i +/- 45 grader).

    Vinklarna styrs av miljöns seed: ``env.reset(seed=...)``.
    """

    def __init__(self, env, max_angle: float = math.degrees(math.atan(2))):
        gym.utils.RecordConstructorArgs.__init__(self, max_angle=max_angle)
        gym.Wrapper.__init__(self, env)
        if not 0 <= max_angle <= 70:
            raise ValueError("max_angle måste vara mellan 0 och 70 grader")
        if getattr(env.unwrapped, "_game", "pong") != "pong":
            raise ValueError("RandomServePong fungerar bara med Pong")
        if env.unwrapped._frameskip != 1:
            raise ValueError("RandomServePong kräver frameskip=1, t.ex. PongNoFrameskip-v4")
        self.max_angle = max_angle
        self.serve_angle = None  # vinkeln för den senaste serven, positiv nedåt
        self._ale = env.unwrapped.ale
        self._ball_was_in_play = False
        self._fractional = False

    def reset(self):
        result = self.env.reset()
        self.serve_angle = None
        self._fractional = False
        self._ball_was_in_play = bool(self._ale.getRAM()[_BALL_Y])
        return result

    def step(self, action):
        if self._fractional and self._will_hit_paddle(action):
            # Racketen bestämmer heltalsfarten. Nollställ bråkdelen före träffen
            # så att returen blir exakt som i originalet.
            self._clear_fraction()
        result = self.env.step(action)
        ram = self._ale.getRAM()
        in_play = bool(ram[_BALL_Y])
        if in_play and not self._ball_was_in_play and ram[_COUNTDOWN] == 0:
            self._serve()
        elif self._fractional and not in_play:
            self._clear_fraction()
        self._ball_was_in_play = in_play
        return result

    def _serve(self):
        self.serve_angle = float(self.np_random.uniform(-self.max_angle, self.max_angle))
        velocity = round(math.tan(math.radians(self.serve_angle)) * 256)
        self._ale.setRAM(_VEL_Y, (velocity >> 8) & 0xFF)
        self._ale.setRAM(_VEL_Y_FRACTION, velocity & 0xFF)
        self._ale.setRAM(_Y_FRACTION, 0)
        self._fractional = velocity & 0xFF != 0

    def _clear_fraction(self):
        self._ale.setRAM(_VEL_Y_FRACTION, 0)
        self._fractional = False

    def _will_hit_paddle(self, action):
        """Provkör en bildruta nära rackets och backa sedan tillbaka."""
        ram = self._ale.getRAM()
        if not any(int(ram[_BALL_X]) in zone for zone in _PADDLE_ZONES):
            return False
        state = self._ale.cloneState(include_rng=True)
        self._ale.act(self.env.unwrapped._action_set[int(action)])
        hit = self._ale.getRAM()[_VEL_X] != ram[_VEL_X]
        self._ale.restoreState(state)
        return bool(hit)
