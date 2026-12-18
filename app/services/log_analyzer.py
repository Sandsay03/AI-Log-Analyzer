from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.ensemble import IsolationForest

# Simple log analyzer using TF-IDF and Isolation Forest for anomaly detection
class LogAnalyzer:

    def __init__(self):

        self.vectorizer = TfidfVectorizer()
        self.model = IsolationForest(contamination=0.1, random_state=42)

        self.trained = False

    def train(self, logs):
        X = self.vectorizer.fit_transform(logs)
        self.model.fit(X)
        self.trained = True

    def detect(self, logs):
        if not self.trained:
            return ["Model not trained"]
        x = self.vectorizer.transform(logs)

        predictions = self.model.predict(x)

        return predictions