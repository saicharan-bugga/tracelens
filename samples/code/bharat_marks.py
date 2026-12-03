# my own work
def find_mean(numbers):
    s = 0   # running sum
    for x in numbers:
        s += x
    return s / len(numbers) if numbers else 0

def letter(m):
    if m >= 85:
        return 'Excellent'
    elif m >= 70:
        return 'Good'
    elif m >= 40:
        return 'Pass'
    return 'Fail'

def show(data):
    for pupil, vals in data.items():
        avg = find_mean(vals)
        print(pupil, round(avg, 1), letter(avg))

show({"Kiran": [40, 55, 61], "Meena": [88, 93, 90]})
