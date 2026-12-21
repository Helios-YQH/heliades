"""Science-Gym Brachistochrone. CPU, vanilla environment, bounded random hill climbing."""
import json, time, platform, sys
from pathlib import Path
import gym, numpy as np, matplotlib, scipy
from sciencegym.simulations.Simulation_Brachistochrone import Sim_Brachistochrone

start, cpu = time.monotonic(), time.process_time()
env = Sim_Brachistochrone(nb_points=8, verbose=False)
endpoints = {}
for seed in range(1221, 1225):
    np.random.seed(seed)
    state = env.reset().copy()
    endpoints[seed] = float(state[-1])
    if state[-1] == env.y_end:
        break
assert seed == 1224 and state[-1] == env.y_end
rng = np.random.default_rng(seed)
best, score = state.copy(), -np.inf
records = [dict(reset=state.tolist(), seed=seed)]
for step in range(env.step_per_eps):
    target = best.copy()
    if step and step < env.step_per_eps - 1:
        target[rng.integers(1, len(state)-1)] += rng.normal(0, .045 * .02**(step/env.step_per_eps))
    a = np.clip((target-state)[1:-1]/env.max_action, -1, 1).astype(np.float32)
    assert env.action_space.contains(a)
    state, reward, done, _ = env.step(a.copy())
    state = state.copy()
    duration = env.calculate_traversal_time(state, env.sample_width, env.g)
    assert state[-1] == -2 and state[0] == 0
    records.append(dict(step=step+1, action=a.tolist(), state=state.tolist(),
                        reward=float(reward), seconds=float(duration), done=done))
    if reward > score:
        best, score = state.copy(), reward
    if done:
        break
path = Path('physics.jsonl')
if '--check' in sys.argv:
    assert records == [json.loads(line) for line in path.read_text().splitlines()]
    print('Exact replay', len(records)-1)
else:
    with path.open('x') as f:
        for row in records:
            print(json.dumps(row, allow_nan=False), file=f)
    stats = dict(reset_endpoint=endpoints, steps=len(records)-1, cpu_s=time.process_time()-cpu,
                 wall_s=time.monotonic()-start, api_cny=0, gpu_s=0, python=platform.python_version(),
                 versions={m.__name__:m.__version__ for m in (np, scipy, matplotlib, gym)},
                 initial_s=records[1]['seconds'], final_s=records[-1]['seconds'],
                 best_s=float(env.best_t), analytic_s=float(env.optimal_t), best_reward=score,
                 total_reward=sum(x['reward'] for x in records[1:]))
    Path('physics_cost.json').write_text(json.dumps(stats, indent=2))
    print(stats)
