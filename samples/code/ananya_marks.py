# Student marks report
def average(marks):
    total = 0
    for value in marks:
        total += value
    return total / len(marks) if marks else 0


def grade(score):
    if score >= 90:
        return "A"
    elif score >= 75:
        return "B"
    elif score >= 50:
        return "C"
    return "F"


def report(students):
    for name, marks in students.items():
        mean = average(marks)
        print(name, round(mean, 2), grade(mean))


report({"Ravi": [91, 85, 78], "Sita": [66, 72, 59]})
