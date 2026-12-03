import statistics

BANDS = [(90, "A"), (75, "B"), (50, "C"), (0, "F")]


class Student:
    def __init__(self, name, marks):
        self.name = name
        self.marks = list(marks)

    @property
    def mean(self):
        return statistics.fmean(self.marks) if self.marks else 0.0

    @property
    def grade(self):
        return next(letter for floor, letter in BANDS if self.mean >= floor)


roster = [Student("Ravi", [91, 85, 78]), Student("Sita", [66, 72, 59])]
for person in sorted(roster, key=lambda s: s.mean, reverse=True):
    print(f"{person.name:10} {person.mean:6.2f} {person.grade}")
