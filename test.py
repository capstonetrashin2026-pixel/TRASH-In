import time
import board
import busio
from adafruit_pca9685 import PCA9685

# I2C
i2c = busio.I2C(board.SCL, board.SDA)

# PCA9685
pca = PCA9685(i2c)
pca.frequency = 50  # Standard servo frequency

# PCA9685 channels
SERVO_1 = 4
SERVO_2 = 7

def set_servo(channel, angle):
    # DS3218 typical pulse range
    min_pulse = 500
    max_pulse = 2500

    pulse_us = min_pulse + (angle / 180) * (max_pulse - min_pulse)

    # Convert microseconds to PCA9685 duty cycle
    period_us = 1_000_000 / pca.frequency
    duty = int((pulse_us / period_us) * 65535)

    pca.channels[channel].duty_cycle = duty


try:
    while True:
        print("0 degrees")
        set_servo(SERVO_1, 0)
        set_servo(SERVO_2, 0)
        time.sleep(2)

        print("90 degrees")
        set_servo(SERVO_1, 90)
        set_servo(SERVO_2, 90)
        time.sleep(2)

        print("180 degrees")
        set_servo(SERVO_1, 180)
        set_servo(SERVO_2, 180)
        time.sleep(2)

        print("90 degrees")
        set_servo(SERVO_1, 90)
        set_servo(SERVO_2, 90)
        time.sleep(2)

except KeyboardInterrupt:
    print("Stopping...")

    # Turn off servo outputs
    pca.channels[SERVO_1].duty_cycle = 0
    pca.channels[SERVO_2].duty_cycle = 0

    pca.deinit()
