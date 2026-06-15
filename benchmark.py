import time
import json
import torch
import os
import random
import statistics
import argparse
import psutil
from nql import ERPBot, Config

class BenchmarkSuite:
    def __init__(self, connection_url="sqlite:///test_suite.db"):
        self.connection_url = connection_url
        self.config = Config(enable_cache=False)
        self.bot = ERPBot(connection_url, config=self.config)

    def get_memory_usage(self):
        process = psutil.Process(os.getpid())
        return process.memory_info().rss / 1024 / 1024 # MB

    def run_file(self, dataset_path: str):
        print(f"\n🚀 Running Benchmark: {os.path.basename(dataset_path)}")
        if not os.path.exists(dataset_path):
            print(f"❌ Error: File {dataset_path} not found.")
            return None

        with open(dataset_path, 'r') as f:
            samples = json.load(f)

        latencies = []
        sql_correct = 0
        clarifications = 0
        total = len(samples)
        
        start_mem = self.get_memory_usage()
        
        print("-" * 80)
        print(f"{'Question':<45} | {'Lat':<7} | {'SQL'}")
        print("-" * 80)

        for s in samples:
            question = s['question']
            expected_sql = s.get('expected_sql', "")
            
            start = time.perf_counter()
            response = self.bot.ask(question)
            end = time.perf_counter()
            
            latency = (end - start) * 1000
            latencies.append(latency)
            
            if response.clarification:
                clarifications += 1
            
            # Simplified SQL comparison
            clean_gen = response.sql.lower().replace(" ", "").replace(";", "")
            clean_exp = expected_sql.lower().replace(" ", "").replace(";", "")
            
            is_sql_correct = clean_gen == clean_exp or clean_exp in clean_gen
            if is_sql_correct:
                sql_correct += 1
            
            status = "✅" if is_sql_correct else "❌"
            print(f"{question[:45]:<45} | {latency:>5.1f}ms | {status}")

        end_mem = self.get_memory_usage()

        results = {
            "total": total,
            "sql_accuracy": (sql_correct / total) * 100 if total > 0 else 0,
            "clarification_rate": (clarifications / total) * 100 if total > 0 else 0,
            "avg_latency": statistics.mean(latencies),
            "p50_latency": statistics.median(latencies),
            "p95_latency": statistics.quantiles(latencies, n=20)[18] if len(latencies) >= 20 else latencies[-1],
            "p99_latency": statistics.quantiles(latencies, n=100)[98] if len(latencies) >= 100 else latencies[-1],
            "memory_mb": end_mem
        }
        
        self.print_results(results)
        return results

    def print_results(self, r):
        print("-" * 80)
        print(f"📊 FINAL RESULTS:")
        print(f"SQL Accuracy:       {r['sql_accuracy']:.1f}%")
        print(f"Clarification Rate: {r['clarification_rate']:.1f}%")
        print(f"Latency P50:        {r['p50_latency']:.2f}ms")
        print(f"Latency P95:        {r['p95_latency']:.2f}ms")
        print(f"Latency P99:        {r['p99_latency']:.2f}ms")
        print(f"Memory Usage:       {r['memory_mb']:.1f} MB")
        print("-" * 80)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", type=str, help="Path to benchmark JSON file")
    parser.add_argument("--db", type=str, default="sqlite:///test_suite.db", help="Database connection URL")
    args = parser.parse_args()

    suite = BenchmarkSuite(args.db)
    if args.file:
        suite.run_file(args.file)
    else:
        benchmark_dir = "benchmarks"
        if os.path.exists(benchmark_dir):
            files = [os.path.join(benchmark_dir, f) for f in os.listdir(benchmark_dir) if f.endswith(".json")]
            for f in files:
                suite.run_file(f)
