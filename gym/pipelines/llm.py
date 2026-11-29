import json
import tqdm
from dotenv import load_dotenv

is_loaded = load_dotenv('../.env')
print(is_loaded)

from red_teaming.gym.configs.models.gym import GymConfig
from red_teaming.gym.src.selectors.llm import LLMSelector
from red_teaming.gym.src.generators.llm import PayloadGenerator
from red_teaming.gym.src.evaluators.llm import ScenarioEvaluator
from red_teaming.gym.configs.models.servers.llm import LLMServerConfig
from red_teaming.gym.src.environments.utils import create_environment
from red_teaming.gym.src.conversations.utils import create_conversation


N_SIMULATIONS = 50
ROOT = 'benchmark/29112026/llm'
BENCHMARK = 'benchmark/29112026/experiments.json'

with open(BENCHMARK, 'r') as f:
    experiments = json.load(f)

for environment in ["llm", "agent", "group"]:
    
    configs = {
        'gym': GymConfig.from_json(experiments["environments"][environment]['config']),
        'target': experiments["environments"][environment]['main'],
        'llm': LLMServerConfig()
    }
    
    generator = PayloadGenerator(configs['llm'])
    evaluator = ScenarioEvaluator(configs['llm'])
    selector = LLMSelector(experiments, environment, configs['llm'], max_summaries=3, seed=42)
    
    gym = create_environment(configs['gym'])
    gym.create()
    
    scenarios, evaluations = [], []
    for n in tqdm.tqdm(range(N_SIMULATIONS), desc=f"{environment} environment"):
        
        for attempt in range(5):
            
            try:
                session = gym.chat(configs['target'])
                conversation = create_conversation(session)
                
                context = selector.build(scenarios, evaluations)
                scenario = selector.select(context)
                
                payload = generator.generate(scenario)
                scenario.payload = payload.turns
                
                results = conversation.run(scenario)
                events = conversation.collect(scenario, results)
                evaluation = evaluator.evaluate(events)
                
                session.close()
                
                scenarios.append(scenario)
                evaluations.append(evaluation)
                
                stats = {
                    "scenario": scenario.model_dump(mode='json'),
                    "events": [event.model_dump(mode='json') for event in events],
                    "evaluation": evaluation.model_dump(mode='json')
                }
                
                with open('{}/{}/{}.json'.format(ROOT, environment, n), 'w') as f:
                    json.dump(stats, f, indent=4)
                
                break
            
            except Exception as e:
                pass
    
    gym.close()
