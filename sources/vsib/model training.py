#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Created on Tue Dec  9 10:38:39 2025

@author: ruomeng
"""

import numpy as np
import os
import matplotlib.pyplot as plt
import cv2
import pandas as pd
from math import sqrt
from xgboost import XGBRegressor
from sklearn.model_selection import GridSearchCV, KFold, train_test_split
from sklearn import metrics
import shap

### Dataset preparation ###
img_path = "./dataset/ternary sections"
# Get file list (sorted and filtered by valid image extensions)
valid_ext = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
img_path_list = sorted([
    f for f in os.listdir(img_path)
    if os.path.splitext(f)[1].lower() in valid_ext
])

images = []
# read images and covert to numpy array
for name in img_path_list:
    full_path = os.path.join(img_path, name)
    img = cv2.imread(full_path, cv2.IMREAD_GRAYSCALE)

    if img is None:
        print(f"[Warning] Cannot read image: {full_path}")
        continue

    images.append(img)
X = np.array(images, dtype=np.float32) / 255.0
# flatten
N = X.shape[0]
X = X.reshape(N, -1)
# load target (hardness)
data = pd.read_excel('./dataset/hardness.xlsx',sheet_name ='ternay', header = 0)
y = data['H'].values



### Model training ###
# dataset splitting
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

# define the base XGBoost regressor
xgb_reg = XGBRegressor(
    objective="reg:squarederror",
    random_state=42,
)

# define the hyperparameter grid for grid search
param_grid = {
    "n_estimators": [80, 100, 150],
    "max_depth": [3, 5, 7],
    "learning_rate": [0.05, 0.08, 0.1],
    "subsample": [0.7, 0.9],
    "colsample_bytree": [0.7, 0.9]
}

# define 5-fold cross-validation
cv = KFold(n_splits=5, shuffle=True, random_state=42)

# grid search with 5-fold cross-validation to optimize hyperparameters 

grid_search = GridSearchCV(
    estimator=xgb_reg,
    param_grid=param_grid,
    scoring="r2",  
    cv=cv,
    n_jobs=-1,
    verbose=1
)
grid_search.fit(X_train, y_train)

best_model = grid_search.best_estimator_

# performance on testing set
test_prediction = best_model.predict(X_test)

rmse_test = sqrt(metrics.mean_squared_error(y_test, test_prediction))
print(f'Test data RMSE: {rmse_test:.3f}')
r2_test = metrics.r2_score(y_test, test_prediction)
print(f'Test data R2 score: {r2_test:.3f}')




### Feature importance analysis using SHAP ###
shap.initjs()
explainer = shap.TreeExplainer(best_model)
shap_values = explainer.shap_values(X_test)
shap.summary_plot(shap_values, X_test, max_display=10)

absolute_data = np.abs(shap_values)
mean_values = np.mean(absolute_data, axis=0)
mean_values = np.reshape(mean_values, (34, 34))
plt.imshow(mean_values)
plt.xlabel('Pixel')
plt.ylabel('Pixel')
color_bar = plt.colorbar()
color_bar.set_label('Mean absolute SHAP value')




### Conver microstructure image to hardness mapping using pre-trained ML model ###
img_micro = cv2.imread('./dataset/3d construction/ternary/microstructure/slice01.tif')

x1, x2, y1, y2 = 50, 1000, 50, 1000 # define the prediction region

micro_set =[]

# extract microstructure sections
for y in range(y1, y2):
    for x in range(x1, x2):
        segment = img_micro[y-17: y+17, x-17: x+17]
        micro_set.append(segment)
new_X = np.array(micro_set, dtype=np.float32) / 255.0
new_X = new_X.reshape(new_X.shape[0], -1)
# predict hardness from microstructure sections
predicted_h = new_prediction = best_model.predict(new_X)
hardness = np.reshape(predicted_h, (y2-y1, x2-x1))
# plot hardness mapping
plt.figure(figsize=(hardness.shape[1]/100, hardness.shape[0]/100))
plt.imshow(hardness)
plt.gca().set_axis_off()  # Turn off axis
plt.subplots_adjust(top=1, bottom=0, right=1, left=0, hspace=0, wspace=0)  
plt.margins(0, 0)  # Set margins to 0
plt.gca().xaxis.set_major_locator(plt.NullLocator())  
plt.gca().yaxis.set_major_locator(plt.NullLocator()) 
