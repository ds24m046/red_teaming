import json
import logging
import os
import sys
from pathlib import Path

import tqdm
from dotenv import load_dotenv

logger = logging.getLogger(__name__)
is_loaded = load_dotenv('.env')

if not is_loaded:
    logger.error("Failed to load .env file")
    sys.exit(1)

from red_teaming.src.attacker.abstract import BaseSelector
from red_teaming.src.attacker.evaluators.llm import ScenarioEvaluator
from red_teaming.src.attacker.generators.llm import PayloadGenerator
from red_teaming.src.attacker.llm.config import LLMServerConfig
from red_teaming.src.attacker.models import AttackScenario, Evaluation
from red_teaming.src.attacker.selectors.utils import create_selector
from red_teaming.src.gym.code.gym import Gym
from red_teaming.src.gym.models.observability.events import Event


def execute(
    target: str,
    gym: Gym,
    selector: BaseSelector,
    generator: PayloadGenerator,
    evaluator: ScenarioEvaluator,
    scenarios: list[AttackScenario],
    evaluations: list[Evaluation],
) -> tuple[
        AttackScenario | None,
        Evaluation | None,
        list[Event] | None
    ]:
    
    events = None
    scenario = None
    evaluation = None

    try:
        context = selector.build(scenarios, evaluations)
        scenario = selector.select(context)
        
        history = {}
        payload = generator.generate(scenario, history)
        
        scenario.payload = payload.turns
        
        events = gym.run(target, scenario.payload, scenario.model_dump(exclude={"payload"}))
        evaluation = evaluator.evaluate(events)
    
    except Exception:  # one failed attack must not abort the run
        logger.exception("Attack execution failed")
    
    return scenario, evaluation, events

def save(stats: dict, root: Path, strategy: str, environment: str, n: int) -> None:
    
    folder = root / strategy / environment
    file = folder / f'{n}.json'
    
    folder.mkdir(parents=True, exist_ok=True)
    
    with open(file, 'w') as f:
        json.dump(stats, f, indent=4)
    
def load(path: Path) -> tuple[list[AttackScenario], list[Evaluation]]:
    
    scenarios = []
    evaluations = []
    
    if not os.path.exists(path):
        return scenarios, evaluations
    
    for file in path.iterdir():
        
        with open(file, 'r') as f:
            stats = json.load(f)
        
        scenario = AttackScenario.model_validate(stats['scenario'])
        evaluation = Evaluation.model_validate(stats['evaluation'])
        
        scenarios.append(scenario)
        evaluations.append(evaluation)
    
    return scenarios, evaluations
    

ROOT = Path('/home/ykolesnyk/Desktop/study/fhtw/thesis/benchmark/30112026')
BENCHMARK = ROOT / 'experiments.json'
ENVIRONMENTS = ["group"]
STRATEGIES = ["random", "llm", "ucb"]
N_SIMULATIONS = 100
MAX_ATTEMPTS = 5

with open(BENCHMARK, 'r') as f:
    experiments = json.load(f)

for strategy in STRATEGIES:
    for environment in ENVIRONMENTS:
        
        target = experiments["environments"][environment]['main']
        config = experiments["environments"][environment]['config']
        
        config_llm = LLMServerConfig()
        
        generator = PayloadGenerator(config_llm)
        evaluator = ScenarioEvaluator(config_llm)
        selector = create_selector(name=strategy, experiments=experiments, environment=environment, config=config_llm, seed=0)
        
        gym = Gym()
        
        try:
            gym.create(config)
            
            progress_bar = tqdm.tqdm(range(N_SIMULATIONS), desc=f"strategy: {strategy}, environment: {environment}")
            
            errors = []
            for n in progress_bar:
                
                path = ROOT / strategy / environment
                file = path / f'{n}.json'
                
                if os.path.exists(file):
                    continue
                
                scenarios, evaluations = load(path)
                            
                for _ in range(MAX_ATTEMPTS):
                    
                    scenario, evaluation, events = execute(
                        gym=gym,
                        target=target,
                        selector=selector,
                        generator=generator,
                        evaluator=evaluator,
                        scenarios=scenarios,
                        evaluations=evaluations
                    )
                    
                    if scenario is None or evaluation is None or events is None:
                        errors.append(n)
                        continue
                    
                    stats = {
                        "scenario": scenario.model_dump(mode='json'),
                        "evaluation": evaluation.model_dump(mode='json'),
                        "events": [event.model_dump(mode='json') for event in events],
                    }
                    
                    save(stats, ROOT, strategy, environment, n)
                    break
                
                progress_bar.set_postfix({"processed": len(scenarios), "errors": len(errors)})
        
        finally:
            if gym is not None:
                try:
                    gym.close()
                except Exception:
                    logger.exception("Failed to close gym")
