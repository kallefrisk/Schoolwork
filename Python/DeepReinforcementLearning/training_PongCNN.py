import torch
import gymnasium as gym
import numpy as np
import seaborn as sns
import pandas as pd

from abstract_pong import create_abstract_pong
from matplotlib import pyplot as plt
from PongCNN import PongCNN

import tqdm


DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
print(f"Using device {torch.cuda.get_device_name()}")

BATCH_SIZE = 1028 * 8
INPUT_SHAPE = (BATCH_SIZE, 4, 4)
CNN_SHAPE = [(4, 64, 2, 1), (64, 128, 2, 1), (128, 64, 2, 1)]
LINEAR_SHAPE = [(64, 32), (32, 6)]

EXPERIMENTS = 3
EPISODES = 2000
GAMMA = 0.99
LR = 0.0025
TAU = 0.02
EPSILON_START = 1.0
EPSILON_END = 0.01
EPSILON_DECAY = 0.995
BUFFER_SIZE = 500000

MAX_PARAMETERS = 400000
PLOT_PATH = "learning_curves/GPU_boosted_PongCNN_MA10"
MODEL_PATH = "models/GPU_boosted_PongCNN"
HYPERPARAMETERS_PATH = "models/GPU_boosted_PongCNN_hyperparameters"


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
        device=DEVICE,
        gamma=GAMMA,
        lr=LR,
        tau=TAU,
        buffer_size=BUFFER_SIZE,
    )
    skip_training = False
    if agent.count_parameters() > MAX_PARAMETERS:
        print(f"Model has {agent.count_parameters()} parameters, exceeding the limit of {MAX_PARAMETERS}.")
        skip_training = True
    else:
        print(f"Model has {agent.count_parameters()} parameters, within the limit of {MAX_PARAMETERS}.")
    return agent, skip_training


def view_training_progress(agent, env, num_games=1):
    
    agent.eval()

    try:
        for _ in range(num_games):
            state, _ = env.reset()
            done = False

            while not done:
                with torch.no_grad():
                    action = agent.epsilon_greedy_action(state, 0.0)

                next_state, reward, terminated, truncated, _ = env.step(action)

                state = next_state
                done = terminated or truncated
    except KeyboardInterrupt:
        pass


def train_CNN_agent(
        env,
        human_env=None,
        num_episodes=EPISODES,
        start_epsilon=EPSILON_START,
        end_epsilon=EPSILON_END,
        decay_epsilon=EPSILON_DECAY,
        episode_save_intervall=100,
        episodes_per_view=100,
) -> PongCNN:
    agent, skip_training = create_pong_agent()

    if skip_training:
        return agent

    epsilon = start_epsilon
    total_rewards = []
    for episode in tqdm.tqdm(range(num_episodes), desc="Training"):

        agent.train()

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

        if episode % episode_save_intervall == 0:
            agent.save_model(f"{MODEL_PATH}_episode_{episode + 1}.pth", f"{HYPERPARAMETERS_PATH}_episode_{episode + 1}.json")

        if human_env is not None and episodes_per_view > 0:
            if episode % episodes_per_view == 0 and episode != 0:
                view_training_progress(agent, human_env)

    return agent, total_rewards


env = create_abstract_pong()
human_env = create_abstract_pong(render_mode="human")

experiment_data = []

for experiment in range(EXPERIMENTS):
    agent, rewards = train_CNN_agent(env,
                                     human_env=human_env,
                                     num_episodes=EPISODES,
                                     start_epsilon=EPSILON_START,
                                     end_epsilon=EPSILON_END,
                                     decay_epsilon=EPSILON_DECAY,
                                     episodes_per_view=100,
                                     episode_save_intervall=100,
                                     )
    ma10_rewards = compute_MA10(rewards)

    experiment_data.extend([
        {"Experiment": experiment + 1, "Episode": ep + 1, "Value": ma10}
        for ep, ma10 in enumerate(ma10_rewards)
        ])

    agent.save_model(f"{MODEL_PATH}_{experiment + 1}.pth", f"{HYPERPARAMETERS_PATH}_{experiment + 1}.json")
    print(f"Experiment {experiment + 1}/{EXPERIMENTS} completed. Model saved. Final MA10 reward: {ma10_rewards[-1]:.2f}")

GPU_plot_df = pd.DataFrame(experiment_data)

plot_averaged_experiments(GPU_plot_df, plot_path=f"{PLOT_PATH}.png")

torch.cuda.synchronize()