"""Verification scenario entry points; never imported by gameplay runtime."""
from contextlib import contextmanager
from pathlib import Path
import os
import sys

SCENARIO_MODULES = {
    'benchmark_profiles': 'verification',
    'cartography': 'knowledge',
    'contract_board_replay': 'procurement',
    'contract_procurement': 'procurement',
    'cross_refresh': 'checkpoint',
    'daily_progression': 'checkpoint',
    'deception_journey': 'investigation',
    'discovery_profiles': 'discovery_profiles',
    'drama_profiles': 'social',
    'economic_feedback': 'economic_feedback',
    'exploration_worker': 'movement',
    'goal_replay': 'replay',
    'informant_search': 'investigation',
    'loom_checks': 'expedition',
    'meal_execution': 'meal_execution',
    'movement_profiles': 'movement',
    'objective_knowledge': 'knowledge',
    'outcome_learning': 'social',
    'party_value_sweep': 'expedition',
    'qualification_tools': 'verification',
    'quest_lifecycle': 'procurement',
    'recovered_replay': 'replay',
    'restore_checkpoint': 'checkpoint',
    'rumor_feedback': 'knowledge',
    'scale_npcs': 'social',
    'site_transition': 'movement',
    'social_interaction': 'social',
    'social_learning_loop': 'social',
    'spatial_registry': 'movement',
    'trade_preferences': 'procurement',
    'verify_recovery': 'replay',
    'witness_inference': 'investigation',
}
GROUPED_MODULES = {name for name in SCENARIO_MODULES.values()
                   if list(SCENARIO_MODULES.values()).count(name) > 1}


def scenario_path(profile):
    return Path(__file__).with_name(SCENARIO_MODULES[profile] + '.py')


def scenario_command(profile, *args):
    """Run the selected verification profile in an isolated Python process."""
    module = SCENARIO_MODULES[profile]
    prefix = [sys.executable, str(scenario_path(profile))]
    if module in GROUPED_MODULES:
        prefix.append(profile)
    return [*prefix, *args]


def exploration_command(worker, *args):
    """Support either the bundled isolated worker or an explicit external one."""
    if Path(worker).resolve() == scenario_path('exploration_worker').resolve():
        return scenario_command('exploration_worker', *args)
    return [sys.executable, str(Path(worker).resolve()), *args]


def dispatch(profiles):
    """Select an entry point without altering its original argument contract."""
    if len(sys.argv) > 1 and sys.argv[1] in profiles:
        name = sys.argv.pop(1)
        return profiles[name]()
    import argparse
    parser = argparse.ArgumentParser(description='Select a verification scenario')
    parser.add_argument('scenario', choices=tuple(profiles))
    parser.parse_args()


@contextmanager
def preserve_database_path(path=None):
    """Restore the caller's Caerness database path even when a scenario fails."""
    key = 'CAERNESS_DB_PATH'
    previous = os.environ.get(key)
    if path is not None:
        os.environ[key] = str(path)
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = previous
