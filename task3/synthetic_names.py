import calendar
from datetime import timedelta

# male first names
MALE = [
    "Muhammad", "Ahmed", "Ali", "Hassan", "Hussain", "Bilal", "Usman", "Umar", "Hamza", "Zain",
    "Saad", "Fahad", "Faisal", "Imran", "Kamran", "Adnan", "Asad", "Danish", "Farhan", "Haris",
    "Junaid", "Kashif", "Nadeem", "Naveed", "Rizwan", "Salman", "Shahzad", "Tariq", "Waqas", "Yasir",
    "Zeeshan", "Arslan", "Ammar", "Awais", "Ayaan", "Babar", "Ehsan", "Fawad", "Ghulam", "Hammad",
    "Irfan", "Jawad", "Khalid", "Mudassar", "Noman", "Obaid", "Qasim", "Raheel", "Sajid", "Shoaib",
    "Talha", "Waseem", "Zubair", "Abdullah", "Ibrahim", "Moiz", "Sohail", "Akbar", "Rashid", "Naeem",
    "Aamir",
]

# female first names
FEMALE = [
    "Ayesha", "Fatima", "Zainab", "Maryam", "Khadija", "Hira", "Sana", "Amna", "Sara", "Iqra",
    "Mahnoor", "Rabia", "Saima", "Nida", "Aqsa", "Areeba", "Bushra", "Farah", "Hina", "Javeria",
    "Kiran", "Laiba", "Madiha", "Mehwish", "Nimra", "Rida", "Sadia", "Samina", "Shazia", "Sidra",
    "Tahira", "Uzma", "Warda", "Yusra", "Zara", "Alishba", "Anam", "Asma", "Erum", "Faiza",
    "Ghazala", "Huma", "Iram", "Komal", "Lubna", "Mehreen", "Nazia", "Rubina", "Saba", "Shabnam",
    "Sobia", "Tayyaba", "Zoya", "Aiman", "Arooj", "Fiza", "Kinza", "Momina", "Noor",
]

# family names
FAMILY = [
    "Khan", "Ahmed", "Ali", "Hussain", "Shah", "Malik", "Butt", "Chaudhry", "Qureshi", "Sheikh",
    "Siddiqui", "Abbasi", "Awan", "Bhatti", "Gill", "Javed", "Kazmi", "Mirza", "Mughal", "Niazi",
    "Rajput", "Rana", "Rizvi", "Syed", "Arain", "Dogar", "Cheema", "Bajwa", "Warraich", "Zaidi",
    "Hashmi", "Raja", "Sial", "Ansari", "Jutt", "Gondal", "Kharal", "Khokhar", "Naqvi", "Gillani",
]

# allowed digits in a lahore cnic
DISTRICT_DIGITS = "12"
ANY_DIGIT = "0123456789"
MALE_LAST_DIGITS = "13579"
FEMALE_LAST_DIGITS = "02468"


class CnicMaker:
    # makes unique lahore cnics starting with 3520
    # the last digit is odd for men and even for women

    def __init__(self, random_generator, taken=()):
        self.random_generator = random_generator

        # cnics already taken, plus every one given out
        self.used_cnics = set(taken)

    def make(self, gender):
        while True:
            cnic = self.build_random_cnic(gender)

            # retry until the cnic is unused
            if cnic not in self.used_cnics:
                self.used_cnics.add(cnic)
                return cnic

    def build_random_cnic(self, gender):
        cnic = "3520"

        district_digit = self.random_generator.choice(DISTRICT_DIGITS)
        cnic = cnic + district_digit

        # seven random middle digits
        for position in range(7):
            random_digit = self.random_generator.choice(ANY_DIGIT)
            cnic = cnic + random_digit

        # last digit shows the gender
        if gender == "M":
            last_digit = self.random_generator.choice(MALE_LAST_DIGITS)
        else:
            last_digit = self.random_generator.choice(FEMALE_LAST_DIGITS)
        cnic = cnic + last_digit

        return cnic


def dob_for_age(random_generator, on_date, age):
    # birthday that makes the person exactly this age on on_date
    birth_year = on_date.year - age

    # use 28 february when the birth year has no 29th
    is_leap_day = on_date.month == 2 and on_date.day == 29
    if is_leap_day and not calendar.isleap(birth_year):
        birthday = on_date.replace(year=birth_year, day=28)
    else:
        birthday = on_date.replace(year=birth_year)

    # go back up to 360 days so birthdays are spread out
    days_back = random_generator.randint(0, 360)
    date_of_birth = birthday - timedelta(days=days_back)
    return date_of_birth
