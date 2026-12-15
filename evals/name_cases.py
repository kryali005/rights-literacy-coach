"""Gold pairs for native-script name matching (PRD R19): public names of well-known music writers and
performers, written in their own script and in the usual Latin spelling, plus pairs of different people.
expected: True = should be flagged as possibly the same person, False = should not."""

CASES = {
    "Devanagari": [
        ("अरिजीत सिंह", "Arijit Singh", True), ("श्रेया घोषाल", "Shreya Ghoshal", True),
        ("लता मंगेशकर", "Lata Mangeshkar", True), ("आशा भोसले", "Asha Bhosle", True),
        ("जावेद अख्तर", "Javed Akhtar", True), ("गुलज़ार", "Gulzar", True),
        ("विशाल ददलानी", "Vishal Dadlani", True), ("सोनू निगम", "Sonu Nigam", True),
        ("अरिजीत सिंह", "Sonu Nigam", False), ("लता मंगेशकर", "Asha Bhosle", False),
    ],
    "Tamil": [
        ("இளையராஜா", "Ilaiyaraaja", True), ("அனிருத் ரவிச்சந்தர்", "Anirudh Ravichander", True),
        ("ஏ. ஆர். ரஹ்மான்", "A. R. Rahman", True), ("வைரமுத்து", "Vairamuthu", True),
        ("சித்ரா", "Chithra", True), ("ஹாரிஸ் ஜெயராஜ்", "Harris Jayaraj", True),
        ("யுவன் ஷங்கர் ராஜா", "Yuvan Shankar Raja", True), ("தேவா", "Deva", True),
        ("இளையராஜா", "Vairamuthu", False), ("தேவா", "Chithra", False),
    ],
    "Hangul": [
        ("이수만", "Lee Soo-man", True), ("박진영", "Park Jin-young", True), ("이지은", "Lee Ji-eun", True),
        ("방시혁", "Bang Si-hyuk", True), ("윤미래", "Yoon Mi-rae", True), ("최유정", "Choi Yoo-jung", True),
        ("강다니엘", "Kang Daniel", True), ("김태연", "Kim Tae-yeon", True),
        ("이수만", "Park Jin-young", False), ("김민수", "Kim Min-ji", False),
    ],
    "Japanese kana": [
        ("やまだ たろう", "Taro Yamada", True), ("さかもと りゅういち", "Ryuichi Sakamoto", True),
        ("うただ ひかる", "Hikaru Utada", True), ("ひさいし じょう", "Joe Hisaishi", True),
        ("なかじま みゆき", "Miyuki Nakajima", True), ("あいみょん", "Aimyon", True),
        ("はまさき あゆみ", "Ayumi Hamasaki", True), ("くわた けいすけ", "Keisuke Kuwata", True),
        ("ほしの げん", "Gen Hoshino", True), ("うただ ひかる", "Ayumi Hamasaki", False),
    ],
}
