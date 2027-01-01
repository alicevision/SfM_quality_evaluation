
=========================================
SfM Camera trajectory quality evaluation
=========================================

Those datasets can be used to evaluate the SfM camera trajectory quality found by AliceVision.

-----------------------------
Usage
-----------------------------

1. Launch the benchmark evaluation, with the folder of the AliceVision executables:
$ python EvaluationLauncher.py -s [...]/install/bin -i ./Benchmarking_Camera_Calibration_2008 -o ./reconstructions -r ./results.json

   Add -v to show the output of the executables, or -l N to only run the first N datasets.

2. Look at the results
  - errors and computation times of all the datasets are in results.json
  - open the stats/ExternalCalib_Report.html file of each dataset in ./reconstructions

-----------------------------
"dense multi-view stereo"
-----------------------------

  - http://cvlabwww.epfl.ch/data/multiview/
  - C. Strecha, W. von Hansen, L. Van Gool, P. Fua, U. Thoennessen
    "On Benchmarking Camera Calibration and Multi-View Stereo for High Resolution Imagery"
     CVPR 2008.

  Modification:
   * Compress image from png to LosslessJPEG (318.9MB => 261.3MB)
   * rename .png.camera to .jpg.camera
   * Intrinsic camera to use (K matrix):
    2759.48;0;1520.69;
    0;2764.16;1006.81;
    0;0;1

