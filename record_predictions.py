"""Scheduled entry point. Writes JSON locally; GitHub Actions publishes the branch."""

import argparse

import prediction_archive


def main():
    parser = argparse.ArgumentParser(description='Record default forecasts in the final 24 hours before kickoff.')
    parser.add_argument('--archive-dir', default='.cache/prediction-history')
    parser.add_argument('--model-version', required=True, help='Actual Git commit ID for this model code.')
    args = parser.parse_args()
    count = prediction_archive.record(args.archive_dir, args.model_version)
    print(f'Saved {count} pregame default predictions. No player props or Odds API requests were used.')


if __name__ == '__main__':
    main()
