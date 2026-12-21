import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import LSTM, Dense, Dropout
from sklearn.preprocessing import MinMaxScaler
import matplotlib.pyplot as plt

# Simulate log data gathering from smartphone sensors
def gather_log_data():
    data_points = 100 * 60  # Simulating 1 minute of data at 100Hz
    timestamps = [datetime.now() + timedelta(seconds=i/100) for i in range(data_points)]
    # Simulating vertical acceleration data with occasional "potholes" as spikes
    acc_values = np.random.normal(0, 1, data_points)
    acc_values[1000:1020] += np.random.normal(10, 1, 20)  # Simulating a pothole
    acc_values[3000:3020] += np.random.normal(5, 1, 20)   # Simulating another pothole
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

# Prepare data for LSTM model
def prepare_data(data, n_steps):
    X, y = [], []
    for i in range(len(data)):
        end_ix = i + n_steps
        if end_ix > len(data)-1:
            break
        seq_x, seq_y = data[i:end_ix], data[end_ix]
        X.append(seq_x)
        y.append(seq_y)
    return np.array(X), np.array(y)

# Define LSTM model
def build_model(n_steps, n_features):
    model = Sequential()
    model.add(LSTM(50, activation='relu', input_shape=(n_steps, n_features)))
    model.add(Dropout(0.2))
    model.add(Dense(1))
    model.compile(optimizer='adam', loss='mse')
    return model

# Main function to simulate the whole process
def main():
    # Gather log data
    log_data = gather_log_data()
    print("Log Data Gathered")

    # Plot the simulated data
    plt.figure(figsize=(12, 6))
    plt.plot(log_data['timestamp'], log_data['acc_z'], label='Vertical Acceleration (acc_z)')
    plt.title('Simulated Vertical Acceleration Data')
    plt.xlabel('Time')
    plt.ylabel('Acceleration (g)')
    plt.legend()
    plt.show()

    # Scale data
    scaler = MinMaxScaler()
    scaled_data = scaler.fit_transform(log_data[['acc_z', 'speed', 'latitude', 'longitude', 'direction']])
    
    # Prepare data for LSTM
    n_steps = 10
    X, y = prepare_data(scaled_data[:, 0], n_steps)  # Only use acc_z for simplicity
    X = X.reshape((X.shape[0], X.shape[1], 1))  # Reshape for LSTM
    
    # Split into train and test sets
    split = int(0.8 * len(X))
    X_train, X_test = X[:split], X[split:]
    y_train, y_test = y[:split], y[split:]
    
    # Build and train LSTM model
    model = build_model(n_steps, X.shape[2])
    model.fit(X_train, y_train, epochs=10, validation_split=0.2)
    print("Model Trained")
    
    # Make predictions
    y_pred = model.predict(X_test, verbose=0)
    
    # Inverse scale predictions
    y_test_inv = scaler.inverse_transform(np.concatenate((y_test.reshape(-1, 1), np.zeros((y_test.shape[0], 4))), axis=1))[:, 0]
    y_pred_inv = scaler.inverse_transform(np.concatenate((y_pred, np.zeros((y_pred.shape[0], 4))), axis=1))[:, 0]
    
    # Plot the results
    plt.figure(figsize=(12, 6))
    plt.plot(log_data['timestamp'][split+n_steps:], y_test_inv, label='Actual', color='blue')
    plt.plot(log_data['timestamp'][split+n_steps:], y_pred_inv, label='Predicted', color='red')
    plt.title('Actual vs Predicted Vertical Acceleration (acc_z)')
    plt.xlabel('Time')
    plt.ylabel('Acceleration (g)')
    plt.legend()
    plt.show()

if __name__ == "__main__":
    main()
