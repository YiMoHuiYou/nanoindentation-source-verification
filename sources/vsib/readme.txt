------ Overview ------

This repository contains experimental and derived data for V–Si–B alloy microstructures, organized for two main purposes:

1. Machine-learning-based localized hardness prediction from 2D microstructure images

2. 3D microstructure reconstruction based on serial sectioning

The dataset combines optical microscopy images, localized hardness values, machine learning scripts, and 3D visualization files. It is intended for research on microstructure–property relationships and data-driven materials modeling. 

------ Directory Structure ------

.
├── hardness_prediction/
│   ├── binary_sections/
│   │   └── *.tif
│   ├── ternary_sections/
│   │   └── *.tif
│   ├── *.xlsx
│   └── *.py
│
└── 3d_construction/
    ├── binary_sections/
    │   ├── hardness/
    │   │   └── *.tif
    │   ├── microstructure/
    │   │   └── *.tif
    │   ├── *.dream3d
    │   └── *.xdmf
    │
    └── ternary_sections/
        ├── hardness/
        │   └── *.tif
        ├── microstructure/
        │   └── *.tif
        ├── *.dream3d
        ├── *.xdmf
        └── *.mp4


Folder: hardness_prediction/

This folder contains data and scripts used for training and evaluating machine learning models for localized hardness prediction.

Files:
*.tif
Grayscale optical microscopy images of microstructure sections.

*.xlsx
Corresponding localized hardness measurements for each microstructure section.

*.py
Python scripts for data preprocessing, feature extraction, model training, and hardness prediction using machine learning methods.


Folder: 3d_construction/

This folder contains data related to 3D microstructure reconstruction based on serial sectioning.

Files:

*.tif
Serial sectioning optical microscopy images and predicted hardness maps used for 3D reconstruction.

*.dream3d
DREAM.3D project files for microstructure reconstruction and processing.

*.xdmf
XDMF files for 3D visualization of the reconstructed microstructure and property distributions.

*.mp4
Video files showing the reconstructed 3D microstructure and hardness evolution.


------ Notes ------

- All images are provided in grayscale format.

- The hardness prediction results are spatially correlated with the corresponding microstructure images.

- The 3D reconstruction files can be opened and edited using DREAM.3D.