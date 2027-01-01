#!/usr/bin/env python3

import argparse
import json
import logging
import os
import subprocess
import sys
import time

# Same descriptor as the photogrammetry template
DESCRIBER_TYPE = "dspsift"

STATISTICS = ("Baseline error statistics", "Angular error statistics")
STATISTICS_VALUES = ("min", "mean", "median", "max")


def run_step(software_dir, name, arguments, output=subprocess.DEVNULL):
    """
    Run an AliceVision executable. Exit with its return code if it fails.
    Return the elapsed time in seconds.
    """
    command = [os.path.join(software_dir, "aliceVision_" + name)] + [str(a) for a in arguments]
    logging.info(". %s", name)
    logging.info(" ".join(command))

    start_time = time.time()
    return_code = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT).returncode
    if return_code != 0:
        logging.error("The following command exited with non-zero exit status (%d):\n%s", return_code, " ".join(command))
        # A negative value is the signal which killed the process: use the shell convention
        sys.exit(return_code if return_code > 0 else 128 - return_code)

    return time.time() - start_time


def parse_statistics(log_path):
    """
    Read the error statistics in the log of qualityEvaluation.
    Each block is a title line followed by lines such as "min: 0.1".
    """
    result = {}
    values = None
    with open(log_path) as log_file:
        for line in log_file:
            title = next((t for t in STATISTICS if t in line), None)
            if title:
                values = result[title] = {}
                continue

            key, _, value = line.strip().partition(":")
            if values is not None and key in STATISTICS_VALUES:
                values[key] = float(value)
            else:
                values = None

    return result


def evaluate_dataset(software_dir, dataset_dir, output_dir, output):
    """
    Reconstruct the cameras of a dataset and compare them to the ground truth.
    The steps are the ones of the AliceVision photogrammetry template.
    Image matching is not needed: on such small datasets, all the image pairs are matched.
    """
    matches_dir = os.path.join(output_dir, "matching")
    pairs_dir = os.path.join(output_dir, "relativePoses")
    stats_dir = os.path.join(output_dir, "stats")
    for directory in (matches_dir, pairs_dir, stats_dir):
        os.makedirs(directory, exist_ok=True)

    camera_init = os.path.join(matches_dir, "cameraInit.sfm")
    tracks = os.path.join(output_dir, "tracksFile.json")
    bootstrap = os.path.join(output_dir, "bootstrap.sfm")
    sfm_data = os.path.join(output_dir, "sfmData.sfm")
    evaluation_log = os.path.join(stats_dir, "evaluation.log")

    with open(os.path.join(dataset_dir, "intrinsics.json")) as f:
        intrinsics = json.load(f)

    times = {}

    times["image_listing"] = run_step(software_dir, "cameraInit", [
        "--imageFolder", os.path.join(dataset_dir, "images"),
        "--output", camera_init,
        "--defaultFocalLength", intrinsics["focalLength"],
        "--defaultFocalRatio", intrinsics["focalRatio"],
        "--defaultOffsetX", intrinsics["offsetX"],
        "--defaultOffsetY", intrinsics["offsetY"],
        "--defaultCameraModel", "pinhole",  # force pinhole camera
        "--sensorDatabase", "",
        "--viewIdMethod", "filename",
    ], output)

    times["compute_features"] = run_step(software_dir, "featureExtraction", [
        "--input", camera_init,
        "--output", matches_dir,
        "--describerTypes", DESCRIBER_TYPE,
        "--describerPreset", "low",
        "--maxThreads", 1,
        "--forceCpuExtraction", 1,
    ], output)

    times["compute_matches"] = run_step(software_dir, "featureMatching", [
        "--input", camera_init,
        "--featuresFolders", matches_dir,
        "--output", matches_dir,
        "--describerTypes", DESCRIBER_TYPE,
    ], output)

    times["build_tracks"] = run_step(software_dir, "tracksBuilding", [
        "--input", camera_init,
        "--featuresFolders", matches_dir,
        "--matchesFolders", matches_dir,
        "--output", tracks,
        "--describerTypes", DESCRIBER_TYPE,
        "--filterTrackForks", 0,
    ], output)

    times["estimate_relative_poses"] = run_step(software_dir, "relativePoseEstimating", [
        "--input", camera_init,
        "--tracksFilename", tracks,
        "--output", pairs_dir,
        "--minInliers", 100,
    ], output)

    times["bootstrap_sfm"] = run_step(software_dir, "sfmBootstrapping", [
        "--input", camera_init,
        "--tracksFilename", tracks,
        "--pairs", pairs_dir,
        "--method", "classic",
        "--output", bootstrap,
    ], output)

    times["expand_sfm"] = run_step(software_dir, "sfmExpanding", [
        "--input", bootstrap,
        "--tracksFilename", tracks,
        "--output", sfm_data,
        "--lockAllIntrinsics", 1,  # do not refine intrinsics
    ], output)

    with open(evaluation_log, "w") as log_file:
        times["quality_evaluation"] = run_step(software_dir, "qualityEvaluation", [
            "--groundTruthPath", dataset_dir,
            "--input", sfm_data,
            "--output", stats_dir,
        ], log_file)

    result = parse_statistics(evaluation_log)
    for title in STATISTICS:
        if set(result.get(title, {})) != set(STATISTICS_VALUES):
            logging.error("'%s' not found in %s", title, evaluation_log)
            sys.exit(1)

    result["time"] = times
    return result


def main():
    parser = argparse.ArgumentParser(description="Run AliceVision SfM on several datasets to evaluate the precision according to a ground truth.")
    parser.add_argument("-s", "--software", required=True, help="Folder of the AliceVision executables (like [...]/install/bin)", metavar="SOFTWARE_PATH")
    parser.add_argument("-i", "--input", required=True, help="Input datasets folder (each dataset is a folder with images/, gt_dense_cameras/ and intrinsics.json)", metavar="DATASETS_PATH")
    parser.add_argument("-o", "--output", default="reconstructions", help="Output folder (it will contain features, matches and reconstructions for each dataset)", metavar="RECONSTRUCTIONS_PATH")
    parser.add_argument("-r", "--result", default="results.json", help="File to store the results", metavar="RESULT_FILE.json")
    parser.add_argument("-l", "--limit", default=-1, type=int, help="Limit the number of reconstructions to perform (negative: no limit)")
    parser.add_argument("-v", "--verbose", help="Show the output of the executables", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)

    if not os.path.isdir(args.software):
        logging.error("Invalid path to the AliceVision executables: %s", args.software)
        sys.exit(1)

    datasets = sorted(os.listdir(args.input))
    if args.limit >= 0:
        datasets = datasets[:args.limit]

    output = None if args.verbose else subprocess.DEVNULL
    results = {}
    for dataset in datasets:
        logging.info(dataset)
        results[dataset] = evaluate_dataset(args.software, os.path.join(args.input, dataset), os.path.join(args.output, dataset), output)

    content = json.dumps(results, sort_keys=True, indent=4, separators=(",", ":"))
    with open(args.result, "w") as result_file:
        result_file.write(content)
    logging.info(content)


if __name__ == "__main__":
    main()
