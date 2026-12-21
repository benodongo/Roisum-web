import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from scipy.stats import variance

# Simulate log data gathering from smartphone sensors
def gather_log_data():
    # Simulate 100Hz data gathering for 1 minute
    data_points = 100 * 60
    timestamps = [datetime.now() + timedelta(seconds=i/100) for i in range(data_points)]
    acc_values = np.random.normal(0, 1, data_points)  # Simulating vertical acceleration data
    latitudes = np.random.uniform(40.0, 42.0, data_points)
    longitudes = np.random.uniform(-70.0, -72.0, data_points)
    speeds = np.random.uniform(20, 60, data_points)  # Speed in km/h
    directions = np.random.uniform(0, 360, data_points)  # Direction in degrees
    
    log_data = pd.DataFrame({
        'timestamp': timestamps,
        'acc_z': acc_values,
        'latitude': latitudes,
        'longitude': longitudes,
        'speed': speeds,
        'direction': directions
    })
    return log_data

# Partition road segments and estimate road surface conditions
def estimate_road_conditions(log_data):
    segment_length = 100  # in meters
    segments = []
    
    # Partition the log data into segments
    for i in range(0, len(log_data), segment_length):
        segment = log_data.iloc[i:i+segment_length]
        if not segment.empty:
            segments.append(segment)
    
    conditions = []
    for segment in segments:
        acc_variance = variance(segment['acc_z'])
        if acc_variance < 0.5:
            condition = 0  # Rough road level 0
        elif 0.5 <= acc_variance < 1.5:
            condition = 1  # Rough road level 1
        else:
            condition = 2  # Rough road level 2
        conditions.append((segment['timestamp'].iloc[0], condition))
    
    return conditions

# Detect changes in road surface conditions
def detect_changes(conditions, historical_conditions):
    detected_changes = []
    for current in conditions:
        current_time, current_condition = current
        past_conditions = [c for c in historical_conditions if c[0].date() == current_time.date()]
        if past_conditions:
            past_condition_avg = np.mean([c[1] for c in past_conditions])
            if current_condition != round(past_condition_avg):
                detected_changes.append((current_time, current_condition))
    return detected_changes

# Main function to simulate the whole process
def main():
    # Gather log data
    log_data = gather_log_data()
    print("Log Data Gathered")
    
    # Estimate road conditions from log data
    current_conditions = estimate_road_conditions(log_data)
    print("Current Road Conditions Estimated")
    
    # Simulated historical data for demonstration purposes
    historical_conditions = [
        (datetime.now() - timedelta(days=i), np.random.randint(0, 3)) for i in range(1, 31)
    ]
    
    # Detect changes in road surface conditions
    changes = detect_changes(current_conditions, historical_conditions)
    print("Changes Detected in Road Surface Conditions")
    
    # Output results
    for change in changes:
        print(f"Change detected at {change[0]}: New condition {change[1]}")
        
if __name__ == "__main__":
    main()
