import pandas as pd
import numpy as np

class AnomalyDetector:
    def __init__(self):
        self.rules = [
            self.rule1, self.rule2, self.rule3, self.rule4,
            self.rule5, self.rule6, self.rule7, self.rule8
        ]

    def apply_rules(self, data, mean, sigma):
        """Terapkan semua aturan Nelson pada data."""
        for rule in self.rules:
            rule(data, mean, sigma)
        
        # Tambahkan kolom ringkasan untuk mempermudah identifikasi anomali
        rule_columns = [col for col in data.columns if col.startswith('Rule')]
        if rule_columns:
            data['AnyRule'] = data[rule_columns].max(axis=1)
        
        return data

    def rule1(self, data, mean, sigma):
        """Rule 1: Satu titik berada di luar batas kendali 3-sigma."""
        upperLimit = mean + 3 * sigma
        lowerLimit = mean - 3 * sigma
        
        # 0 untuk normal, 1 untuk anomali
        data['Rule1'] = ((data['value'] > upperLimit) | (data['value'] < lowerLimit)).astype(int)

    def rule2(self, data, mean, sigma):
        """Rule 2: Sembilan titik berturut-turut berada di satu sisi garis tengah."""
        values = [0] * len(data)
        
        if len(data) < 9:
            data['Rule2'] = values
            return
            
        for i in range(len(data) - 8):  # Perlu 9 titik berturut-turut
            window = data['value'].iloc[i:i+9]
            # Semua titik di atas mean atau semua titik di bawah mean
            if all(x > mean for x in window) or all(x < mean for x in window):
                for j in range(i, i+9):
                    values[j] = 1
        
        data['Rule2'] = values

    def rule3(self, data, mean, sigma):
        """Rule 3: Enam titik berturut-turut terus meningkat atau menurun."""
        values = [0] * len(data)
        
        if len(data) < 6:
            data['Rule3'] = values
            return
            
        for i in range(len(data) - 5):  # Perlu 6 titik berturut-turut
            window = data['value'].iloc[i:i+6].values
            
            # Cek tren meningkat
            increasing = all(window[j] <= window[j+1] for j in range(5))
            
            # Cek tren menurun
            decreasing = all(window[j] >= window[j+1] for j in range(5))
            
            if increasing or decreasing:
                for j in range(i, i+6):
                    values[j] = 1
        
        data['Rule3'] = values

    def rule4(self, data, mean, sigma):
        """Rule 4: Empat belas titik berturut-turut bergerak naik-turun secara bergantian (zigzag)."""
        values = [0] * len(data)
        if len(data) < 14:
            data['Rule4'] = values
            return
        for i in range(len(data) - 13):
            window = data['value'].iloc[i:i+14].values
            diffs = np.diff(window)
            # Cek apakah setiap perubahan arah selalu bergantian tanda
            if all(diffs[j] * diffs[j+1] < 0 for j in range(12)):
                for j in range(i, i+14):
                    values[j] = 1
        data['Rule4'] = values

    def rule5(self, data, mean, sigma):
        """Rule 5: Dua dari tiga titik berturut-turut berada di luar batas 2-sigma di sisi yang sama."""
        values = [0] * len(data)
        if len(data) < 3:
            data['Rule5'] = values
            return
        upper_2sigma = mean + 2 * sigma
        lower_2sigma = mean - 2 * sigma
        for i in range(len(data) - 2):
            window = data['value'].iloc[i:i+3]
            above = [x for x in window if x > upper_2sigma]
            below = [x for x in window if x < lower_2sigma]
            # Minimal 2 di atas 2σ dan di atas mean
            if len(above) >= 2 and all(x > mean for x in above):
                for j in range(i, i+3):
                    values[j] = 1
            # Minimal 2 di bawah -2σ dan di bawah mean
            elif len(below) >= 2 and all(x < mean for x in below):
                for j in range(i, i+3):
                    values[j] = 1
        data['Rule5'] = values

    def rule6(self, data, mean, sigma):
        """Rule 6: Empat dari lima titik berturut-turut berada di luar batas 1-sigma di sisi yang sama."""
        values = [0] * len(data)
        if len(data) < 5:
            data['Rule6'] = values
            return
        upper_1sigma = mean + sigma
        lower_1sigma = mean - sigma
        for i in range(len(data) - 4):
            window = data['value'].iloc[i:i+5]
            above = [x for x in window if x > upper_1sigma]
            below = [x for x in window if x < lower_1sigma]
            if len(above) >= 4 and all(x > mean for x in above):
                for j in range(i, i+5):
                    values[j] = 1
            elif len(below) >= 4 and all(x < mean for x in below):
                for j in range(i, i+5):
                    values[j] = 1
        data['Rule6'] = values

    def rule7(self, data, mean, sigma):
        """Rule 7: Lima belas titik berturut-turut berada dalam batas 1-sigma."""
        values = [0] * len(data)
        
        if len(data) < 15:
            data['Rule7'] = values
            return
            
        upper_1sigma = mean + sigma
        lower_1sigma = mean - sigma
        
        for i in range(len(data) - 14):  # Perlu 15 titik berturut-turut
            window = data['value'].iloc[i:i+15]
            
            # Cek apakah semua titik berada dalam batas 1-sigma
            if all(lower_1sigma <= x <= upper_1sigma for x in window):
                # Tandai semua 15 titik
                for j in range(i, i+15):
                    values[j] = 1
        
        data['Rule7'] = values

    def rule8(self, data, mean, sigma):
        """Rule 8: Delapan titik berturut-turut berada di luar batas 1-sigma di kedua sisi garis tengah."""
        values = [0] * len(data)
        if len(data) < 8:
            data['Rule8'] = values
            return
        upper_1sigma = mean + sigma
        lower_1sigma = mean - sigma
        for i in range(len(data) - 7):
            window = data['value'].iloc[i:i+8]
            # Semua titik di luar 1 sigma
            if all((x > upper_1sigma or x < lower_1sigma) for x in window):
                # Ada minimal satu di atas mean dan satu di bawah mean
                if any(x > mean for x in window) and any(x < mean for x in window):
                    for j in range(i, i+8):
                        values[j] = 1
        data['Rule8'] = values