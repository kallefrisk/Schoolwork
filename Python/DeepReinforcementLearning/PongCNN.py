import torch
import random
import numpy as np

from torch import nn
from collections import deque, namedtuple


Transition = namedtuple(
    "Transition", ("state", "action", "reward", "next_state", "terminated")
)
Batch = namedtuple(
    "Batch", ("states", "actions", "rewards", "next_states", "terminateds")
)

class ReplayMemory:
    """Replay buffer storing transitions and sampling mini-batches."""

    def __init__(self, capacity: int, batch_size: int):
        if capacity <= 0 or batch_size <= 0:
            raise ValueError("capacity and batch_size must be positive")
        self.batch_size = batch_size
        self.memory = deque(maxlen=capacity)

    def __len__(self):
        return len(self.memory)

    def add(self, state, action, reward, next_state, terminated):
        # Store independent copies so later changes to an observation cannot
        # modify transitions already in the replay buffer.
        self.memory.append(
            Transition(
                np.asarray(state, dtype=np.float32).copy(),
                int(action),
                float(reward),
                np.asarray(next_state, dtype=np.float32).copy(),
                bool(terminated),
            )
        )

    def sample(self) -> Batch:
        if len(self.memory) < self.batch_size:
            raise ValueError(
                f"Need at least {self.batch_size} transitions, "
                f"but buffer contains {len(self.memory)}."
            )

        transitions = random.sample(self.memory, self.batch_size)
        states, actions, rewards, next_states, terminateds = zip(*transitions)

        if isinstance(actions[0], int):
            actions = torch.as_tensor(actions, dtype=torch.int64)
        else:
            actions = torch.stack(actions)
        return Batch(
            states=torch.as_tensor(np.asarray(states), dtype=torch.float32),
            actions=actions,
            rewards=torch.as_tensor(rewards, dtype=torch.float32),
            next_states=torch.as_tensor(np.asarray(next_states), dtype=torch.float32),
            terminateds=torch.as_tensor(terminateds, dtype=torch.float32),
        )


class Qnet(nn.Module):
    """
    A simple CNN-based Q-network for Pong.
    
    Parameters:
        input_shape: Tuple[int, int, int] - The shape of the input (batch_size, channels, length).
        cnn_shape: List[Tuple[int, int, int, int]] - The configuration of the CNN encoder layers (in_channels, out_channels, kernel_size, stride).
        linear_shape: List[Tuple[int, int]] - The configuration of the linear decoder layers (in_features, out_features).
        use_gradient: bool - Whether to allow gradient updates for this network.
    """

    

    def __init__(self, input_shape, cnn_shape, linear_shape, device, use_gradient: bool = True):
        super().__init__()
        self.input_shape = input_shape
        self.cnn_shape = cnn_shape
        self.linear_shape = linear_shape
        self.NORMALIZATION_ARRAY = torch.tensor([210, 210, 210, 160]).to(device)

        self.assert_shapes()    # Test whether the shapes are compatible

        self.use_gradient = use_gradient
        self.encoder = nn.ModuleList()
        self.decoder = nn.ModuleList()

        for i, (in_channels, out_channels, kernel_size, stride) in enumerate(cnn_shape):
            conv_layer = nn.Conv1d(in_channels, out_channels, kernel_size, stride, device=device)
            self.encoder.append(conv_layer)
            self.encoder.append(nn.ReLU())

        for i, (in_features, out_features) in enumerate(linear_shape):
            linear_layer = nn.Linear(in_features, out_features, device=device)
            self.decoder.append(linear_layer)
            if i < len(linear_shape) - 1:
                self.decoder.append(nn.ReLU())

        if not self.use_gradient:
            self._freeze_parameters()
    
    def _freeze_parameters(self):
        for param in self.parameters():
            param.requires_grad = False

    def assert_shapes(self):
        # Compute the output length after passing through the CNN layers
        input_length = self.input_shape[2]  # Assuming input_shape is (batch_size, channels, length)
        for i, (in_channels, out_channels, kernel_size, stride) in enumerate(self.cnn_shape):
            output_length = (input_length - kernel_size) // stride + 1
            input_length = output_length

        output_length *= self.cnn_shape[-1][1]  # Multiply by the number of output channels of the last CNN layer

        assert output_length == self.linear_shape[0][0], f"Output length {output_length} does not match expected {self.linear_shape[0][0]}"


    def encode(self, x):
        for layer in self.encoder:
            x = layer(x)
        return x

    def decode(self, x):
        for layer in self.decoder:
            x = layer(x)
        return x

    def forward(self, x):
        x = (x / self.NORMALIZATION_ARRAY).mT
        x = self.encode(x)
        x = nn.Flatten()(x)  # Flatten the output before passing to the decoder
        x = self.decode(x)
        return x

    def count_parameters(self):
        return sum(p.numel() for p in self.parameters() if p.requires_grad)


class PongCNN(nn.Module):
    """
    A CNN-based model for playing Pong, consisting of a Q-network and a target network.
    
    Parameters:
        input_shape: Tuple[int, int, int] - The shape of the input (batch_size, channels, length).
        cnn_shape: List[Tuple[int, int, int, int]] - The configuration of the CNN encoder layers (in_channels, out_channels, kernel_size, stride).
        linear_shape: List[Tuple[int, int]] - The configuration of the linear decoder layers (in_features, out_features).
        params: Additional parameters for training and optimization.
    """
    def __init__(self, input_shape, cnn_shape, linear_shape, **params):
        super().__init__()
        self.layers = []

        self.torch_device = params.get("device", torch.device("cpu"))
        self.gamma = params.get("gamma", 0.99)
        self.lr = params.get("lr", 0.001)
        self.tau = params.get("tau", 0.001)
        self.buffer_size = params.get("buffer_size", 10000)
        self.batch_size = input_shape[0]

        self.Qnet = Qnet(input_shape, cnn_shape, linear_shape, device=self.torch_device, use_gradient=True)
        self.Tnet = Qnet(input_shape, cnn_shape, linear_shape, device=self.torch_device, use_gradient=False)
        self.Tnet.load_state_dict(self.Qnet.state_dict())

        self.buffer = ReplayMemory(self.buffer_size, self.batch_size)
        self.optimizer = torch.optim.Adam(self.Qnet.parameters(), lr=self.lr)

    def epsilon_greedy_action(self, state, epsilon):
        state = torch.as_tensor(np.asarray(state), dtype=torch.float32).unsqueeze(0)  # Add batch dimension
        if random.random() < epsilon:
            return random.randint(0, self.Qnet.linear_shape[-1][1] - 1)  # Random action
        else:
            with torch.no_grad():
                q_values = self.Qnet(state.to(self.torch_device))
                return q_values.argmax().item()  # Greedy action

    def add_transition(self, state, action, reward, next_state, terminated):
        state = torch.as_tensor(np.asarray(state), dtype=torch.float32)
        action = torch.as_tensor(action, dtype=torch.int64)
        reward = torch.as_tensor(reward, dtype=torch.float32)
        next_state = torch.as_tensor(np.asarray(next_state), dtype=torch.float32)
        terminated = torch.as_tensor(terminated, dtype=torch.float32)
        self.buffer.add(state, action, reward, next_state, terminated)

    def update_target_network(self):
        for target_param, online_param in zip(self.Tnet.parameters(), self.Qnet.parameters()):
            target_param.copy_(self.tau * online_param.data + (1.0 - self.tau) * target_param.data)

    def batch_update(self):
        if len(self.buffer) < self.batch_size:
            return  # Not enough samples to update

        batch = self.buffer.sample()
        states, actions, rewards, next_states, terminateds = (
            batch.states.to(self.torch_device),
            batch.actions.to(self.torch_device),
            batch.rewards.to(self.torch_device),
            batch.next_states.to(self.torch_device),
            batch.terminateds.to(self.torch_device),
        )

        # Compute Q values for current states
        q_values = self.Qnet(states).gather(1, actions.unsqueeze(1)).squeeze(1)

        # Compute target Q values for next states
        with torch.no_grad():
            next_q_values = self.Tnet(next_states)
            max_next_q_values = next_q_values.max(dim=1).values
            target_q_values = rewards + (1 - terminateds) * self.gamma * max_next_q_values

        # Compute loss
        loss = nn.functional.mse_loss(q_values, target_q_values)

        # Backpropagation
        self.optimizer.zero_grad()
        loss.backward()
        self.optimizer.step()

        self.update_target_network()

    def count_parameters(self):
        return Qnet.count_parameters(self.Qnet)

    def display_model_hyperparameters(self):
        print("Model Hyperparameters:")
        print(f"Gamma: {self.gamma}")
        print(f"Learning Rate: {self.lr}")
        print(f"Tau: {self.tau}")
        print(f"Buffer Size: {self.buffer_size}")
        print(f"Batch Size: {self.batch_size}")

    def _hyperparameters(self):
        """Return the information needed to recreate this model."""
        return {
            "input_shape": self.Qnet.input_shape,
            "cnn_shape": self.Qnet.cnn_shape,
            "linear_shape": self.Qnet.linear_shape,
            "gamma": self.gamma,
            "lr": self.lr,
            "tau": self.tau,
            "buffer_size": self.buffer_size,
            "batch_size": self.batch_size,
        }

    def save_model(self, save_path, hyperparameters_path):
        """Save the online network and the configuration needed to rebuild it."""
        torch.save(self.Qnet.state_dict(), save_path)
        torch.save(self._hyperparameters(), hyperparameters_path)

    def load_model(self, load_path, hyperparameters_path):
        """Load a model, rebuilding its networks from the saved architecture."""
        hyperparameters = torch.load(
            hyperparameters_path, map_location=self.torch_device, weights_only=False
        )

        # Restore the configuration before creating the networks. Changing only
        # Qnet's shape attributes after construction does not change its layers.
        input_shape = hyperparameters["input_shape"]
        cnn_shape = hyperparameters["cnn_shape"]
        linear_shape = hyperparameters["linear_shape"]
        self.gamma = hyperparameters.get("gamma", self.gamma)
        self.lr = hyperparameters.get("lr", self.lr)
        self.tau = hyperparameters.get("tau", self.tau)
        self.buffer_size = hyperparameters.get("buffer_size", self.buffer_size)
        self.batch_size = hyperparameters.get("batch_size", self.batch_size)

        self.Qnet = Qnet(
            input_shape, cnn_shape, linear_shape,
            device=self.torch_device, use_gradient=True
        )
        self.Tnet = Qnet(
            input_shape, cnn_shape, linear_shape,
            device=self.torch_device, use_gradient=False
        )

        state_dict = torch.load(
            load_path, map_location=self.torch_device, weights_only=True
        )
        self.Qnet.load_state_dict(state_dict)
        self.Tnet.load_state_dict(self.Qnet.state_dict())

        # The optimizer must reference the newly created Qnet parameters.
        self.optimizer = torch.optim.Adam(self.Qnet.parameters(), lr=self.lr)
        self.buffer = ReplayMemory(self.buffer_size, self.batch_size)
        return self

    @classmethod
    def initialize(cls, model_path, hyperparameters_path, **params):
        """Create and return a PongCNN instance from saved model files.

        Example:
            model = PongCNN.initialize("pong.pt", "pong_config.pt", device=device)
        """
        hyperparameters = torch.load(
            hyperparameters_path,
            map_location=params.get("device", "cpu"),
            weights_only=False,
        )

        # Explicit arguments override values stored in the configuration
        # (most commonly this is used to select a device).
        config = {**hyperparameters, **params}
        model = cls(
            config.pop("input_shape"),
            config.pop("cnn_shape"),
            config.pop("linear_shape"),
            **config,
        )
        return model.load_model(model_path, hyperparameters_path)

    def load_from_files(self, model_path, hyperparameters_path):
        """Compatibility wrapper for loading into an existing instance."""
        return self.load_model(model_path, hyperparameters_path)