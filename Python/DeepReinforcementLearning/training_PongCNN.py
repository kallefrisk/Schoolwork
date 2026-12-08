import torch
import gymnasium as gym
import numpy as np
import seaborn as sns
import pandas as pd

from abstract_pong import create_abstract_pong
from matplotlib import pyplot as plt
from PongCNN import PongCNN

import time
import tqdm


DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")

BATCH_SIZE = 1024 * 32
INPUT_SHAPE = (BATCH_SIZE, 4, 4)
CNN_SHAPE = [(4, 128, 2, 1), (128, 256, 2, 1), (256, 512, 2, 1)]
LINEAR_SHAPE = [(512, 128), (128, 32), (32, 6)]

EXPERIMENTS = 1
EPISODES = 10
GAMMA = 0.99
LR = 0.001
TAU = 0.001
EPSILON_START = 1.0
EPSILON_END = 0.1
EPSILON_DECAY = EPSILON_END ** (1 / 1000)
BUFFER_SIZE = 500000

MAX_PARAMETERS = 400000
PLOT_PATH = "learning_curves/GPU_boosted_PongCNN_MA10.png"
MODEL_PATH = "models/GPU_boosted_PongCNN.pth"
HYPERPARAMETERS_PATH = "models/GPU_boosted_PongCNN_hyperparameters.json"


def compute_MA10(returns: list[float]) -> list[float]:
    """Compute the moving average of the last 10 returns."""
    ma10 = []
    for i in range(len(returns)):
        if i < 9:
            ma10.append(np.mean(returns[:i + 1]))
        else:
            ma10.append(np.mean(returns[i - 9:i + 1]))
    return ma10


def plot_averaged_experiments(plot_df: pd.DataFrame, plot_path: str = None):
    """Plot the mean MA10 reward across experiments."""

    plt.figure(figsize=(12, 6))
    sns.lineplot(
        data=plot_df,
        x="Episode",
        y="Value",
        estimator="mean",
        errorbar="sd",
        err_style="band",
    )
    plt.title("Average MA10 reward across experiments")
    plt.grid(True)
    plt.tight_layout()
    if plot_path is not None:
        plt.savefig(plot_path)
    plt.show()


def create_pong_agent():
    agent = PongCNN(
        input_shape=INPUT_SHAPE,
        cnn_shape=CNN_SHAPE,
        linear_shape=LINEAR_SHAPE,
        device=DEVICE
    )
    skip_training = False
    if agent.count_parameters() > MAX_PARAMETERS:
        print(f"Model has {agent.count_parameters()} parameters, exceeding the limit of {MAX_PARAMETERS}.")
        skip_training = True
    else:
        print(f"Model has {agent.count_parameters()} parameters, within the limit of {MAX_PARAMETERS}.")
    return agent, skip_training


def train_CNN_agent(
        env,
        num_episodes=EPISODES,
        start_epsilon=EPSILON_START,
        end_epsilon=EPSILON_END,
        decay_epsilon=EPSILON_DECAY,
) -> PongCNN:
    agent, skip_training = create_pong_agent()

    if skip_training:
        return agent

    epsilon = start_epsilon
    total_rewards = []
    for episode in tqdm.tqdm(range(num_episodes), desc="Training"):
        state, _ = env.reset()
        done = False
        total_reward = 0

        while not done:
            action = agent.epsilon_greedy_action(state, epsilon)
            next_state, reward, terminated, truncated, _ = env.step(action)
            done = terminated or truncated

            agent.add_transition(state, action, reward, next_state, done)
            agent.batch_update()

            state = next_state
            total_reward += reward

        epsilon = max(end_epsilon, epsilon * decay_epsilon)
        total_rewards.append(total_reward)
    return agent, total_rewards


env = create_abstract_pong()

experiment_data = []

start_GPU_time = time.time()

for experiment in range(EXPERIMENTS):
    agent, rewards = train_CNN_agent(env,
                                     num_episodes=EPISODES,
                                     start_epsilon=EPSILON_START,
                                     end_epsilon=EPSILON_END,
                                     decay_epsilon=EPSILON_DECAY,
                                     )
    ma10_rewards = compute_MA10(rewards)

    experiment_data.extend([
        {"Experiment": experiment + 1, "Episode": ep + 1, "Value": ma10}
        for ep, ma10 in enumerate(ma10_rewards)
        ])

    agent.save_model(MODEL_PATH, HYPERPARAMETERS_PATH)

end_GPU_time = time.time()

GPU_plot_df = pd.DataFrame(experiment_data)

print(f"GPU training completed in {end_GPU_time - start_GPU_time:.2f} seconds")

plot_averaged_experiments(GPU_plot_df, plot_path=PLOT_PATH)

torch.cuda.synchronize()