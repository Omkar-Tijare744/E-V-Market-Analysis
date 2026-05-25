# -*- coding: utf-8 -*-
"""
Created on Wed Apr 29 15:21:10 2026

@author: omkar
"""

"""
Machine Learning Models Module
"""

import numpy as np
from sklearn.linear_model import LinearRegression, Ridge, Lasso
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split, cross_val_score
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

class AdvancedForecastModel:
    """Multiple ML models for forecasting"""
    
    def __init__(self):
        self.models = {
            'Linear Regression': LinearRegression(),
            'Ridge Regression': Ridge(alpha=1.0),
            'Lasso Regression': Lasso(alpha=0.1),
            'Random Forest': RandomForestRegressor(n_estimators=100, random_state=42)
        }
        self.best_model = None
        self.best_model_name = None
        self.metrics = {}
    
    def train_and_evaluate(self, hist_data, forecast_years):
        """Train multiple models and select the best"""
        
        if len(hist_data) < 3:
            return None
        
        hist_data = hist_data.sort_values('Year')
        X = np.arange(len(hist_data)).reshape(-1, 1)
        y = hist_data['Sales'].values
        
        # Train/test split for evaluation
        test_size = max(1, int(len(X) * 0.2))
        if len(X) - test_size > 1:
            X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        else:
            X_train, X_test, y_train, y_test = X, X, y, y
        
        results = {}
        
        for name, model in self.models.items():
            try:
                model.fit(X_train, y_train)
                y_pred = model.predict(X_test)
                
                results[name] = {
                    'r2': r2_score(y_test, y_pred) if len(y_test) > 1 else 0,
                    'mae': mean_absolute_error(y_test, y_pred) if len(y_test) > 1 else 0,
                    'rmse': np.sqrt(mean_squared_error(y_test, y_pred)) if len(y_test) > 1 else 0,
                    'model': model
                }
            except:
                results[name] = {'r2': -999, 'mae': 999, 'rmse': 999, 'model': None}
        
        # Select best model by R² score
        best = max(results.items(), key=lambda x: x[1]['r2'])
        self.best_model_name = best[0]
        self.best_model = best[1]['model']
        self.metrics = best[1]
        
        # Make predictions
        last_year = hist_data['Year'].max()
        future_X = np.arange(len(hist_data), len(hist_data) + forecast_years).reshape(-1, 1)
        predictions = self.best_model.predict(future_X)
        
        return {
            'predictions': predictions,
            'last_year': last_year,
            'model_name': self.best_model_name,
            'metrics': self.metrics,
            'future_years': [last_year + i + 1 for i in range(forecast_years)]
        }

def detect_anomalies(data, contamination=0.05):
    """Detect anomalies using Isolation Forest"""
    
    from sklearn.ensemble import IsolationForest
    
    if len(data) < 10:
        return None
    
    iso_forest = IsolationForest(contamination=contamination, random_state=42)
    anomalies = iso_forest.fit_predict(data)
    
    return anomalies == -1