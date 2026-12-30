import torch
import os
import numpy as np
import seaborn as sns
import pandas as pd

from abstract_pong import create_abstract_pong
from matplotlib import pyplot as plt
from PongCNN import PongCNN

import tqdm


DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")
if torch.cuda.is_available():
    print(f"Using device {torch.cuda.get_device_name()}")
else:
    print("Using CPU")

BATCH_SIZE = 1024 * 8
INPUT_SHAPE = (BATCH_SIZE, 4, 4)
CNN_SHAPE = [(4, 50, 2, 1), (50, 100, 2, 1), (100, 50, 2, 1)]
LINEAR_SHAPE = [(50, 20), (20, 6)]

EXPERIMENTS = 1
EPISODES = 2500
GAMMA = 0.99
LR = 0.002
TAU = 0.008
EPSILON_START = 1.0
EPSILON_END = 0.01
EPSILON_DECAY = 0.992
BUFFER_SIZE = 400000
UPDATE_INTERVAL = 5 # Set to 1 to update every step

MAX_PARAMETERS = 400000
PLOT_FOLDER = "learning_curves"
PLOT_PATH = os.path.join(PLOT_FOLDER, "quarter_full_GPU_boosted_PongCNN_MA10")
MODEL_FOLDER = "quarter_full_training_models"
MODEL_PATH = os.path.join(MODEL_FOLDER, "GPU_boosted_PongCNN")
HYPERPARAMETERS_PATH = os.path.join(MODEL_FOLDER, "GPU_boosted_PongCNN_hyperparameters")

EPISODES_PER_VIEW = 100
EPISODES_PER_SAVE = 50

os.makedirs(PLOT_FOLDER, exist_ok=True)
os.makedirs(MODEL_FOLDER, exist_ok=True)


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


def view_training_progress(agent, num_games=1):
    
    agent.eval()

    env = create_abstract_pong(render_mode="human", random_serve=True)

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
    finally:
        env.close()


def train_CNN_agent(
        env,
        experiment,
        num_episodes=EPISODES,
        start_epsilon=EPSILON_START,
        end_epsilon=EPSILON_END,
        decay_epsilon=EPSILON_DECAY,
        episode_save_intervall=EPISODES_PER_SAVE,
        episodes_per_view=EPISODES_PER_VIEW,
) -> PongCNN:
    agent, skip_training = create_pong_agent()

    if skip_training:
        return agent, []

    epsilon = start_epsilon
    total_rewards = []
    for episode in tqdm.tqdm(range(num_episodes), desc=f"Experiment {experiment} || Training"):

        agent.train()

        state, _ = env.reset()
        done = False
        total_reward = 0
        total_steps = 0

        while not done:
            action = agent.epsilon_greedy_action(state, epsilon)
            next_state, reward, terminated, truncated, _ = env.step(action)
            done = terminated or truncated

            agent.add_transition(state, action, reward, next_state, terminated)
            total_steps += 1
            if total_steps % UPDATE_INTERVAL == 0:    # Only update every UPDATE_INTERVAL:th step to speed up training
                agent.batch_update()

            state = next_state
            total_reward += reward

        epsilon = max(end_epsilon, epsilon * decay_epsilon)
        total_rewards.append(total_reward)

        if (episode + 1) % episode_save_intervall == 0:
            agent.save_model(f"{MODEL_PATH}_experiment_{experiment}_episode_{episode + 1}.pth", f"{HYPERPARAMETERS_PATH}_experiment_{experiment}_episode_{episode + 1}.pt")

        if episodes_per_view is not None and episodes_per_view > 0:
            if (episode + 1) % episodes_per_view == 0:
                view_training_progress(agent)

    return agent, total_rewards


env = create_abstract_pong(random_serve=True)

experiment_data = []

for experiment in range(EXPERIMENTS):
    agent, rewards = train_CNN_agent(env,
                                     experiment=experiment,
                                     num_episodes=EPISODES,
                                     start_epsilon=EPSILON_START,
                                     end_epsilon=EPSILON_END,
                                     decay_epsilon=EPSILON_DECAY,
                                     episodes_per_view=EPISODES_PER_VIEW,
                                     episode_save_intervall=EPISODES_PER_SAVE,
                                     )
    if not rewards:
        continue
    ma10_rewards = compute_MA10(rewards)

    experiment_data.extend([
        {"Experiment": experiment + 1, "Episode": ep + 1, "Value": ma10}
        for ep, ma10 in enumerate(ma10_rewards)
        ])

    agent.save_model(f"{MODEL_PATH}_experiment_{experiment}_episode_{EPISODES}.pth", f"{HYPERPARAMETERS_PATH}_experiment_{experiment}_episode_{EPISODES}.pt")
    print(f"Experiment {experiment + 1}/{EXPERIMENTS} completed. Model saved. Final MA10 reward: {ma10_rewards[-1]:.2f}")

env.close()

GPU_plot_df = pd.DataFrame(experiment_data)

plot_averaged_experiments(GPU_plot_df, plot_path=f"{PLOT_PATH}.png")

torch.cuda.synchronize()