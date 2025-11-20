"""
Windows-Compatible Load Testing Script for FastAPI Database Connection Pool
Equivalent to: ab -n 1000 -c 100 http://localhost:8000/api/projects

Usage:
    python windows_load_test.py
    
Requirements:
    pip install requests
"""

import requests
from concurrent.futures import ThreadPoolExecutor, as_completed
import time
import json
import statistics
from datetime import datetime
from typing import Dict, List, Any
import sys


class DatabaseConnectionPoolTester:
    """
    Load tester specifically designed to detect database connection pool leaks.
    Windows-compatible, no Apache Bench required.
    """
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.results = []
        self.baseline_pool_status = None
        self.final_pool_status = None
    
    def get_pool_status(self) -> Dict[str, Any]:
        """Fetch current connection pool status from /health/pool endpoint"""
        try:
            response = requests.get(f"{self.base_url}/health/pool", timeout=10)
            if response.status_code == 200:
                return response.json()
            else:
                return {"error": f"HTTP {response.status_code}", "available": False}
        except requests.exceptions.ConnectionError:
            return {"error": "Cannot connect to server", "available": False}
        except Exception as e:
            return {"error": str(e), "available": False}
    
    def make_request(self, request_num: int, endpoint: str) -> Dict[str, Any]:
        """Make a single HTTP request and measure performance"""
        start_time = time.time()
        try:
            response = requests.get(f"{self.base_url}{endpoint}", timeout=30)
            elapsed = time.time() - start_time
            
            return {
                "request_num": request_num,
                "success": True,
                "status_code": response.status_code,
                "response_time_ms": round(elapsed * 1000, 2),
                "timestamp": datetime.now().isoformat()
            }
        except requests.exceptions.Timeout:
            elapsed = time.time() - start_time
            return {
                "request_num": request_num,
                "success": False,
                "error": "Request timeout (30s)",
                "response_time_ms": round(elapsed * 1000, 2),
                "timestamp": datetime.now().isoformat()
            }
        except requests.exceptions.ConnectionError as e:
            elapsed = time.time() - start_time
            return {
                "request_num": request_num,
                "success": False,
                "error": "Connection error - possibly pool exhausted",
                "response_time_ms": round(elapsed * 1000, 2),
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            elapsed = time.time() - start_time
            return {
                "request_num": request_num,
                "success": False,
                "error": str(e)[:100],
                "response_time_ms": round(elapsed * 1000, 2),
                "timestamp": datetime.now().isoformat()
            }
    
    def run_load_test(self, endpoint: str = "/api/projects", 
                      total_requests: int = 1000, 
                      concurrent_workers: int = 100) -> Dict[str, Any]:
        """
        Run concurrent load test equivalent to: ab -n 1000 -c 100
        """
        print("=" * 70)
        print("🧪 DATABASE CONNECTION POOL LOAD TEST")
        print("=" * 70)
        print(f"📍 Endpoint:           {self.base_url}{endpoint}")
        print(f"📊 Total Requests:     {total_requests}")
        print(f"🔀 Concurrent Workers: {concurrent_workers}")
        print(f"⏰ Started at:         {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)
        
        # Step 1: Get baseline pool status
        print("\n📋 STEP 1: Getting baseline pool status...")
        self.baseline_pool_status = self.get_pool_status()
        
        if "error" in self.baseline_pool_status:
            print(f"   ⚠️  WARNING: Could not fetch pool status: {self.baseline_pool_status['error']}")
            print(f"   Make sure /health/pool endpoint exists and server is running")
        else:
            print(f"    Baseline captured:")
            print(f"      • In use: {self.baseline_pool_status.get('in_use', 'N/A')}")
            print(f"      • Available: {self.baseline_pool_status.get('available', 'N/A')}")
            print(f"      • Utilization: {self.baseline_pool_status.get('utilization_percentage', 'N/A')}%")
        
        # Step 2: Run load test
        print(f"\n🚀 STEP 2: Sending {total_requests} requests with {concurrent_workers} concurrent workers...")
        start_time = time.time()
        
        with ThreadPoolExecutor(max_workers=concurrent_workers) as executor:
            futures = [
                executor.submit(self.make_request, i, endpoint)
                for i in range(1, total_requests + 1)
            ]
            
            completed = 0
            for future in as_completed(futures):
                result = future.result()
                self.results.append(result)
                completed += 1
                
                # Progress indicator every 10%
                if completed % (total_requests // 10) == 0:
                    progress = (completed / total_requests) * 100
                    print(f"   ⏳ Progress: {completed}/{total_requests} ({progress:.0f}%) completed...")
        
        total_time = time.time() - start_time
        
        # Step 3: Immediately check pool status
        print(f"\n📋 STEP 3: Checking pool status immediately after load...")
        immediate_pool = self.get_pool_status()
        
        if "error" not in immediate_pool:
            print(f"   📊 Immediate post-load:")
            print(f"      • In use: {immediate_pool.get('in_use', 'N/A')}")
            print(f"      • Utilization: {immediate_pool.get('utilization_percentage', 'N/A')}%")
        
        # Step 4: Wait and check again
        print(f"\n⏳ STEP 4: Waiting 10 seconds for pool to settle...")
        time.sleep(10)
        self.final_pool_status = self.get_pool_status()
        
        if "error" not in self.final_pool_status:
            print(f"    Final pool status:")
            print(f"      • In use: {self.final_pool_status.get('in_use', 'N/A')}")
            print(f"      • Available: {self.final_pool_status.get('available', 'N/A')}")
            print(f"      • Utilization: {self.final_pool_status.get('utilization_percentage', 'N/A')}%")
        
        # Calculate statistics
        return self._calculate_statistics(total_time)
    
    def _calculate_statistics(self, total_time: float) -> Dict[str, Any]:
        """Calculate performance and leak detection statistics"""
        successful = [r for r in self.results if r["success"]]
        failed = [r for r in self.results if not r["success"]]
        response_times = [r["response_time_ms"] for r in successful]
        
        stats = {
            "total_requests": len(self.results),
            "successful": len(successful),
            "failed": len(failed),
            "success_rate": round((len(successful) / len(self.results)) * 100, 2),
            "total_time_seconds": round(total_time, 2),
            "requests_per_second": round(len(self.results) / total_time, 2)
        }
        
        if response_times:
            response_times.sort()
            stats.update({
                "avg_response_time_ms": round(statistics.mean(response_times), 2),
                "min_response_time_ms": round(min(response_times), 2),
                "max_response_time_ms": round(max(response_times), 2),
                "median_response_time_ms": round(statistics.median(response_times), 2),
                "p95_response_time_ms": round(response_times[int(len(response_times) * 0.95)], 2),
                "p99_response_time_ms": round(response_times[int(len(response_times) * 0.99)], 2)
            })
        
        return stats
    
    def analyze_connection_leaks(self) -> Dict[str, Any]:
        """Analyze if there are connection leaks based on pool status"""
        analysis = {
            "leak_detected": False,
            "severity": "none",
            "findings": [],
            "recommendations": []
        }
        
        if "error" in self.baseline_pool_status or "error" in self.final_pool_status:
            analysis["findings"].append("⚠️  Cannot analyze - pool status unavailable")
            return analysis
        
        baseline_util = self.baseline_pool_status.get("utilization_percentage", 0)
        final_util = self.final_pool_status.get("utilization_percentage", 0)
        baseline_in_use = self.baseline_pool_status.get("in_use", 0)
        final_in_use = self.final_pool_status.get("in_use", 0)
        
        utilization_increase = final_util - baseline_util
        connections_not_returned = final_in_use - baseline_in_use
        
        # Leak detection logic
        if utilization_increase > 10:
            analysis["leak_detected"] = True
            analysis["severity"] = "critical"
            analysis["findings"].append(
                f"❌ CRITICAL: Pool utilization increased by {utilization_increase:.1f}% "
                f"(from {baseline_util:.1f}% to {final_util:.1f}%)"
            )
        elif utilization_increase > 5:
            analysis["leak_detected"] = True
            analysis["severity"] = "warning"
            analysis["findings"].append(
                f"⚠️  WARNING: Pool utilization increased by {utilization_increase:.1f}% "
                f"(from {baseline_util:.1f}% to {final_util:.1f}%)"
            )
        else:
            analysis["findings"].append(
                f" PASS: Pool utilization returned to baseline: "
                f"{baseline_util:.1f}% → {final_util:.1f}% (Δ{utilization_increase:+.1f}%)"
            )
        
        if connections_not_returned > 5:
            analysis["leak_detected"] = True
            analysis["severity"] = "critical"
            analysis["findings"].append(
                f"❌ CRITICAL: {connections_not_returned} connections not returned to pool"
            )
        elif connections_not_returned > 2:
            analysis["leak_detected"] = True
            analysis["severity"] = "warning"
            analysis["findings"].append(
                f"⚠️  WARNING: {connections_not_returned} connections not returned to pool"
            )
        else:
            analysis["findings"].append(
                f" PASS: All connections returned to pool "
                f"(in_use: {baseline_in_use} → {final_in_use})"
            )
        
        # Add recommendations if leaks detected
        if analysis["leak_detected"]:
            analysis["recommendations"].extend([
                "1. Check database.py: Ensure get_db() has proper try-finally block",
                "2. Verify all FastAPI routes close database sessions",
                "3. Look for 'QueuePool limit reached' errors in application logs",
                "4. Increase pool_size and max_overflow in database configuration"
            ])
        
        return analysis
    
    def _print_performance_metrics(self, stats: Dict[str, Any]) -> None:
        """Print performance metrics section"""
        print(f"\n🏁 PERFORMANCE METRICS:")
        print(f"   Total Requests:        {stats['total_requests']}")
        print(f"   Successful:            {stats['successful']} ({stats['success_rate']}%)")
        print(f"   Failed:                {stats['failed']} ({100 - stats['success_rate']:.2f}%)")
        print(f"   Total Time:            {stats['total_time_seconds']} seconds")
        print(f"   Requests per Second:   {stats['requests_per_second']}")
    
    def _print_response_time_metrics(self, stats: Dict[str, Any]) -> None:
        """Print response time metrics section"""
        if stats.get('avg_response_time_ms'):
            print(f"\n⏱️  RESPONSE TIME METRICS:")
            print(f"   Average:               {stats['avg_response_time_ms']} ms")
            print(f"   Minimum:               {stats['min_response_time_ms']} ms")
            print(f"   Maximum:               {stats['max_response_time_ms']} ms")
            print(f"   Median (50th):         {stats['median_response_time_ms']} ms")
            print(f"   95th Percentile:       {stats['p95_response_time_ms']} ms")
            print(f"   99th Percentile:       {stats['p99_response_time_ms']} ms")
    
    def _print_leak_analysis(self, leak_analysis: Dict[str, Any]) -> None:
        """Print connection leak analysis section"""
        print(f"\n🔍 CONNECTION LEAK ANALYSIS:")
        
        if leak_analysis["leak_detected"]:
            severity_emoji = "🔴" if leak_analysis["severity"] == "critical" else "🟡"
            print(f"   {severity_emoji} STATUS: LEAK DETECTED ({leak_analysis['severity'].upper()})")
        else:
            print(f"   🟢 STATUS: NO LEAKS DETECTED")
        
        for finding in leak_analysis["findings"]:
            print(f"   {finding}")
        
        if leak_analysis["recommendations"]:
            print(f"\n💡 RECOMMENDATIONS:")
            for rec in leak_analysis["recommendations"]:
                print(f"   {rec}")
    
    def _print_pool_comparison(self) -> None:
        """Print pool status comparison table"""
        if "error" not in self.baseline_pool_status and "error" not in self.final_pool_status:
            print(f"\n📊 POOL STATUS COMPARISON:")
            print(f"   {'Metric':<25} {'Before':<15} {'After':<15} {'Change':<15}")
            print(f"   {'-'*25} {'-'*15} {'-'*15} {'-'*15}")
            
            baseline_in_use = self.baseline_pool_status.get('in_use', 0)
            final_in_use = self.final_pool_status.get('in_use', 0)
            baseline_util = self.baseline_pool_status.get('utilization_percentage', 0)
            final_util = self.final_pool_status.get('utilization_percentage', 0)
            
            print(f"   {'Connections In Use':<25} {baseline_in_use:<15} {final_in_use:<15} {final_in_use - baseline_in_use:+d}")
            print(f"   {'Utilization %':<25} {baseline_util:<15.2f} {final_util:<15.2f} {final_util - baseline_util:+.2f}")
            print(f"   {'Available':<25} {self.baseline_pool_status.get('available', 'N/A'):<15} {self.final_pool_status.get('available', 'N/A'):<15}")
    
    def _print_final_verdict(self, stats: Dict[str, Any], leak_analysis: Dict[str, Any]) -> None:
        """Print final verdict section"""
        print(f"\n{'=' * 70}")
        if stats['success_rate'] >= 95 and not leak_analysis['leak_detected']:
            print(" VERDICT: Database connection pool is HEALTHY")
        elif stats['success_rate'] >= 80 and leak_analysis['severity'] != 'critical':
            print("⚠️  VERDICT: Database connection pool has MINOR ISSUES")
        else:
            print("❌ VERDICT: Database connection pool has CRITICAL ISSUES")
        print("=" * 70)
    
    def print_results(self, stats: Dict[str, Any]):
        """Print comprehensive test results"""
        print("\n" + "=" * 70)
        print("📊 LOAD TEST RESULTS")
        print("=" * 70)
        
        self._print_performance_metrics(stats)
        self._print_response_time_metrics(stats)
        
        leak_analysis = self.analyze_connection_leaks()
        self._print_leak_analysis(leak_analysis)
        self._print_pool_comparison()
        self._print_final_verdict(stats, leak_analysis)


def main():
    """Main function to run the load test"""
    tester = DatabaseConnectionPoolTester("http://localhost:8000")
    
    # Run test with same parameters as: ab -n 1000 -c 100
    stats = tester.run_load_test(
        endpoint="/api/projects",
        total_requests=1000,
        concurrent_workers=100
    )
    
    # Print comprehensive results
    tester.print_results(stats)
    
    print(f"\n💾 Full results saved in memory. Access via tester.results")
    
    return tester


if __name__ == "__main__":
    tester = main()
