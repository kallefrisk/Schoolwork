"""Preview a pretrained PongCNN in abstract_pong with a visible window."""

import gymnasium as gym
import torch

from abstract_pong import create_abstract_pong
from PongCNN import PongCNN

NUMBER = "experiment_0_episode_100"
CHECKPOINT_PATH = f"quarter_full_training_models/GPU_boosted_PongCNN_{NUMBER}.pth"
PARAMETERS_PATH = f"quarter_full_training_models/GPU_boosted_PongCNN_hyperparameters_{NUMBER}.pt"


def main():
	env = create_abstract_pong(render_mode="human", random_serve=True)
	try:
		model = PongCNN.initialize(CHECKPOINT_PATH, PARAMETERS_PATH)
		model.eval()

		observation, _ = env.reset()
		while True:
			state = torch.as_tensor(observation, dtype=torch.float32)

			with torch.inference_mode():
				action = model.epsilon_greedy_action(state, 0)

			observation, _, terminated, truncated, _ = env.step(action)
			if terminated or truncated:
				observation, _ = env.reset()
	except KeyboardInterrupt:
		pass
	finally:
		env.close()


if __name__ == "__main__":
	main()
