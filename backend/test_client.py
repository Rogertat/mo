import httpx
import asyncio
import json
import time
import os
from config_example import SAMPLE_XDR_CONFIG, SAMPLE_CREDENTIALS
import logging

logger = logging.getLogger(__name__)

class AutotagTestClient:
    def __init__(self, base_url: str = None):
        if base_url is None:
            # Use environment variable or default
            host = os.getenv('API_HOST', 'localhost')
            port = os.getenv('API_PORT', '8000')
            protocol = os.getenv('API_PROTOCOL', 'https')
            base_url = f"{protocol}://{host}:{port}"
        self.base_url = base_url
    
    def _get_config_data(self, xdr_config: dict) -> dict:
        """Helper method to extract config data from nested structure"""
        if 'details' in xdr_config:
            return xdr_config['details']
        return xdr_config
    
    async def test_implementation(self, xdr_config: dict, credentials: dict):
        """Test the full implementation process"""
        async with httpx.AsyncClient(timeout=60.0) as client:
            # Start implementation
            logger.info("Starting Adobe Launch Implementation...")
            
            payload = {
                "xdr_config": xdr_config,
                "credentials": credentials
            }
            
            response = await client.post(f"{self.base_url}/implementations", json=payload)
            
            if response.status_code != 200:
                logger.error(f"❌ Failed to start implementation: {response.text}")
                return
            
            result = response.json()
            implementation_id = result["implementation_id"]
            logger.info(f"🚀 Implementation started with ID: {implementation_id}")
            
            # Monitor progress
            await self.monitor_progress(client, implementation_id)
    
    async def monitor_progress(self, client: httpx.AsyncClient, implementation_id: str):
        """Monitor implementation progress with detailed step information"""
        logger.info("\n📊 Monitoring Implementation Progress...")
        logger.info("=" * 60)
        
        completed = False
        last_step = -1
        
        while not completed:
            response = await client.get(f"{self.base_url}/implementations/{implementation_id}")
            
            if response.status_code != 200:
                logger.error(f"❌ Failed to get progress: {response.text}")
                break
            
            progress = response.json()
            
            # Print progress only if step changed or status changed
            current_step = progress["current_step"]
            if current_step != last_step:
                self.print_progress(progress)
                last_step = current_step
            
            if progress["status"] in ["completed", "error"]:
                completed = True
                if progress["status"] == "completed":
                    logger.info("\n🎉 Implementation completed successfully!")
                    self.print_results(progress["results"])
                    await self.print_detailed_results(client, implementation_id, progress)
                else:
                    logger.info("\n❌ Implementation failed!")
                    self.print_error_details(progress)
            else:
                await asyncio.sleep(3)  # Wait 3 seconds before checking again
    
    def print_progress(self, progress: dict):
        """Print formatted progress with more details"""
        status_icons = {
            "pending": "⏳",
            "running": "🔄",
            "completed": "✅",
            "error": "❌"
        }
        
        current_step = progress["current_step"]
        total_steps = progress["total_steps"]
        
        logger.info(f"\n🔄 Progress: Step {current_step + 1}/{total_steps}")
        logger.info("-" * 50)
        
        # Print all steps with their status
        for i, step in enumerate(progress["steps"]):
            icon = status_icons.get(step["status"], "❓")
            status = step["status"].upper()
            
            if i == current_step and step["status"] == "running":
                logger.info(f"{icon} [{status}] {step['name']} - {step['description']}")
                if step.get("started_at"):
                    logger.info(f"    Started: {step['started_at']}")
            elif step["status"] == "completed":
                logger.info(f"{icon} [{status}] {step['name']}")
                if step.get("result") and isinstance(step["result"], dict):
                    # Show some result details
                    if "count" in step["result"]:
                        logger.info(f"    Created: {step['result']['count']} items")
                    elif "extension_ids" in step["result"]:
                        logger.info(f"    Extensions: {list(step['result']['extension_ids'].keys())}")
                    elif "includes_global_rule" in step["result"]:
                        logger.info(f"    Rules: {step['result']['count']} (includes global Page View rule)")
            elif step["status"] == "error":
                logger.info(f"{icon} [{status}] {step['name']}")
                logger.info(f"    Error: {step.get('error', 'Unknown error')}")
            else:
                logger.info(f"{icon} [{status}] {step['name']}")
    
    def print_error_details(self, progress: dict):
        """Print detailed error information"""
        logger.info("\n🔍 Error Details:")
        logger.info("-" * 30)
        
        for i, step in enumerate(progress["steps"]):
            if step["status"] == "error":
                logger.error(f"Step {i+1}: {step['name']}")
                logger.info(f"   Error: {step.get('error', 'No error message')}")
                if step.get("result"):
                    logger.info(f"   Additional Info: {step['result']}")
    
    async def print_detailed_results(self, client: httpx.AsyncClient, implementation_id: str, progress: dict):
        """Print detailed results of the implementation"""
        logger.info("\n🔍 Detailed Implementation Analysis:")
        logger.info("=" * 50)
        
        results = progress.get("results", {})
        
        # Print extension mapping
        if "extension_ids" in results:
            logger.info("\n🔧 Extension IDs:")
            for ext_name, ext_id in results["extension_ids"].items():
                logger.info(f"  • {ext_name}: {ext_id}")
        
        # Print global rule info
        if results.get("global_rule_created"):
            logger.info("\n🌐 Global Rule:")
            logger.info("  • Page View Rule Using API: ✅ Created")
            logger.info(f"  • XDR-based Rules: {results.get('xdr_rules_count', 0)}")
            logger.info(f"  • Total Rules: {results.get('rules_count', 0)}")
        
        # Print environment details
        if results.get("environment_list"):
            logger.info("\n🌍 Environment Details:")
            for env in results["environment_list"]:
                logger.info(f"  • {env['name']} ({env['stage']})")
                logger.info(f"    Environment ID: {env['id']}")
                if env.get('library_url'):
                    logger.info(f"    Library URL: {env['library_url']}")
                print()
        
        # Print head tag scripts
        if results.get("head_tag_scripts"):
            logger.info("\n📜 Implementation Scripts:")
            for stage, script in results["head_tag_scripts"].items():
                logger.info(f"  {stage.title()} Environment:")
                logger.info(f"    {script}")
                print()
        
        # Analyze step results
        for i, step in enumerate(progress["steps"]):
            if step["status"] == "completed" and step.get("result"):
                logger.info(f"\n📋 Step {i+1} - {step['name']}:")
                result = step["result"]
                
                if isinstance(result, dict):
                    if "count" in result:
                        if "includes_global_rule" in result:
                            logger.info(f"  Total rules created: {result['count']} (includes global Page View rule)")
                        else:
                            logger.info(f"  Items created: {result['count']}")
                    
                    if "extension_ids" in result:
                        logger.info("  Extension mapping:")
                        for name, id_val in result["extension_ids"].items():
                            logger.info(f"    • {name}: {id_val}")
                    
                    if "environment_details" in result:
                        env_details = result["environment_details"]
                        logger.info(f"  Environments created: {len(env_details['environments'])}")
                        for env in env_details["environments"]:
                            logger.info(f"    • {env['name']}: {env['id']}")
                    
                    if "data_elements" in result and isinstance(result["data_elements"], list):
                        logger.info(f"  Data elements: {len(result['data_elements'])}")
                        for i, de in enumerate(result["data_elements"][:3]):  # Show first 3
                            if "data" in de and "attributes" in de["data"]:
                                logger.info(f"    • {de['data']['attributes'].get('name', f'Element {i+1}')}")
                    
                    if "rules" in result and isinstance(result["rules"], list):
                        logger.info(f"  Rules: {len(result['rules'])}")
                        for i, rule in enumerate(result["rules"][:5]):  # Show first 5
                            if "data" in rule and "attributes" in rule["data"]:
                                rule_name = rule['data']['attributes'].get('name', f'Rule {i+1}')
                                logger.info(f"    • {rule_name}")
                                # Highlight the global rule
                                if "Page View Rule Using API" in rule_name:
                                    logger.info("      🌐 Global Page Load Rule")

    def print_results(self, results: dict):
        """Print implementation results summary"""
        logger.info("\n📋 Implementation Results Summary:")
        logger.info("=" * 40)
        
        key_metrics = [
            ("property_name", "📄 Property"),
            ("extensions_count", "🔧 Extensions"),
            ("data_elements_count", "📊 Data Elements"),
            ("rules_count", "📝 Total Rules"),
            ("global_rule_created", "🌐 Global Rule"),
            ("xdr_rules_count", "📋 XDR Rules"),
            ("environments_count", "🌍 Environments"),
            ("domain", "🌐 Domain"),
            ("platform", "💻 Platform")
        ]
        
        for key, label in key_metrics:
            value = results.get(key, 'N/A')
            if key == "global_rule_created":
                value = "✅ Created" if value else "❌ Not Created"
            logger.info(f"  {label}: {value}")
        
        # Display environment details
        if results.get("environment_list"):
            logger.info("\n🌍 Environment Details:")
            for env in results["environment_list"]:
                logger.info(f"  • {env['name']} ({env['stage']})")
                logger.info(f"    ID: {env['id']}")
                if env.get('library_url'):
                    logger.info(f"    Library URL: {env['library_url']}")
        
        # Display environment IDs
        if results.get("environment_ids"):
            logger.info("\n🆔 Environment IDs:")
            for stage, env_id in results["environment_ids"].items():
                logger.info(f"  • {stage.title()}: {env_id}")
        
        # Display head tag scripts
        if results.get("head_tag_scripts"):
            logger.info("\n📜 Head Tag Scripts:")
            for stage, script in results["head_tag_scripts"].items():
                logger.info(f"  • {stage.title()}:")
                logger.info(f"    {script}")
                print()

    async def test_preview(self, xdr_config: dict):
        """Test configuration preview without running implementation"""
        logger.info("Previewing Configuration...")
        
        # Call the preview endpoint
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.base_url}/preview-implementation", json=xdr_config)
                
                if response.status_code == 200:
                    preview = response.json()
                    self.print_preview_results(preview)
                else:
                    logger.error(f"❌ Preview failed: {response.text}")
                    # Fallback to local preview
                    await self.test_local_preview(xdr_config)
                    
            except Exception as e:
                logger.error(f"❌ Preview API error: {e}")
                # Fallback to local preview
                await self.test_local_preview(xdr_config)
    
    def print_preview_results(self, preview: dict):
        """Print API preview results"""
        logger.info(f"\n🏗️ Property: {preview['property']['name']}")
        logger.info(f"🌐 Domain: {preview['property']['domain']}")
        logger.info(f"💻 Platform: {preview['property']['platform']}")
        
        # Data elements
        data_elements = preview.get('data_elements', {})
        logger.info(f"\n📊 Data Elements ({data_elements.get('total', 0)}):")
        
        if 'by_scope' in data_elements:
            for scope, count in data_elements['by_scope'].items():
                logger.info(f"  • {scope}: {count}")
        
        # Show first few data elements
        if 'elements' in data_elements:
            for element in data_elements['elements'][:5]:
                logger.info(f"  • {element['name']} → {element['path']}")
            
            if len(data_elements['elements']) > 5:
                logger.info(f"  ... and {len(data_elements['elements']) - 5} more")
        
        # Rules
        rules = preview.get('rules', {})
        logger.info(f"\n📝 Rules ({rules.get('total', 0)} + 1 global):")
        logger.info("  🌐 Global: Page View Rule Using API")
        
        if 'by_trigger' in rules:
            for trigger, count in rules['by_trigger'].items():
                logger.info(f"  📋 {trigger}: {count}")
        
        # Show first few rules
        if 'rules' in rules:
            for rule in rules['rules'][:5]:
                logger.info(f"  • {rule['name']}")
            
            if len(rules['rules']) > 5:
                logger.info(f"  ... and {len(rules['rules']) - 5} more")
        
        # Extensions
        extensions = preview.get('extensions', [])
        logger.info(f"\n🔧 Extensions ({len(extensions)}):")
        for ext in extensions:
            logger.info(f"  • {ext['name']} ({ext['type']})")

    async def test_local_preview(self, xdr_config: dict):
        """Local preview logic as fallback"""
        # Handle nested structure where config might be in 'details'
        config_data = self._get_config_data(xdr_config)
        
        # Simulate the naming logic locally
        domain = config_data.get("project_domain", "unknown.com").replace("www.", "")
        platform = config_data.get("project_platform", "web")
        property_name = f"01|{domain}|{platform}"
        
        logger.info(f"\n📄 Property Name: {property_name}")
        
        # Extract data elements and rules using local logic
        data_elements = self.extract_data_elements_local(xdr_config)
        rules = self.extract_rules_local(xdr_config)
        
        logger.info(f"\n📊 Data Elements ({len(data_elements)}):")
        for element in data_elements[:5]:  # Show first 5
            logger.info(f"  • {element['name']} → {element['path']}")
        if len(data_elements) > 5:
            logger.info(f"  ... and {len(data_elements) - 5} more")
        
        logger.info(f"\n📝 Rules ({len(rules)} + 1 global):")
        logger.info("  🌐 Global: Page View Rule Using API")
        for rule in rules[:5]:  # Show first 5
            logger.info(f"  • {rule['name']} ({rule['trigger']})")
        if len(rules) > 5:
            logger.info(f"  ... and {len(rules) - 5} more")

    def extract_data_elements_local(self, xdr_config: dict) -> list:
        """Extract data elements locally"""
        data_elements = []
        counter = 1
        
        # Handle nested structure where config might be in 'details'
        config_data = self._get_config_data(xdr_config)
        
        for goal in config_data.get('goals', []):
            for kpi_category in goal.get('kpi_categories', []):
                for kpi in kpi_category.get('kpis', []):
                    for dimension in kpi.get('dimensions', []):
                        dimension_name = dimension.get('dimension_name')
                        evars = dimension.get('evars', [])
                        
                        for evar in evars:
                            evar_scope = "Global"
                            data_layer_paths = evar.get('data_layer_path', ["form.name"])
                            
                            for path in data_layer_paths:
                                auto_increment = str(counter).zfill(2)
                                clean_dimension = dimension_name.replace(" ", "")
                                element_name = f"{auto_increment}|{evar_scope}|{clean_dimension}"
                                data_elements.append({
                                    "name": element_name,
                                    "path": path,
                                    "evar": evar.get('evar_name')
                                })
                                counter += 1
        
        return data_elements

    def extract_rules_local(self, xdr_config: dict) -> list:
        """Extract rules locally"""
        rules = []
        counter = 1
        
        # Handle nested structure where config might be in 'details'
        config_data = self._get_config_data(xdr_config)
        
        for goal in config_data.get('goals', []):
            for kpi_category in goal.get('kpi_categories', []):
                for kpi in kpi_category.get('kpis', []):
                    for metric in kpi.get('metrics', []):
                        metric_name = metric.get('metric_name', 'Unnamed')
                        events = metric.get('events', [])
                        
                        for event in events:
                            event_scope = event.get('event_scope', 'Global')
                            trigger_type = event.get('event_trigger_type', 'Pageload')
                            
                            auto_increment = str(counter).zfill(2)
                            static_value = "Adobe Analytics"
                            rule_name = f"{auto_increment}|{event_scope}|{trigger_type}|{static_value}|{metric_name}"
                            
                            rules.append({
                                "name": rule_name,
                                "event": event.get('event_name'),
                                "trigger": trigger_type
                            })
                            counter += 1
        
        return rules

    async def validate_config(self, xdr_config: dict):
        """Validate configuration using the API"""
        logger.info("Validating Configuration...")
        
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(f"{self.base_url}/validate-config", json=xdr_config)
                
                if response.status_code == 200:
                    validation = response.json()
                    
                    if validation["valid"]:
                        logger.info("Configuration is valid!")
                        logger.info(f"Statistics: {validation['statistics']}")
                    else:
                        logger.error("Configuration has issues:")
                        for issue in validation["issues"]:
                            logger.info(f"  • {issue}")
                else:
                    logger.error(f"❌ Validation failed: {response.text}")
                    
            except Exception as e:
                logger.error(f"❌ Validation error: {e}")

async def main():
    """Main test function with enhanced options"""
    client = AutotagTestClient()
    
    logger.info("🧪 Adobe Launch Autotag Implementation Test Client")
    logger.info("=" * 60)
    
    # Validate configuration first
    await client.validate_config(SAMPLE_XDR_CONFIG)
    
    logger.info("\n" + "=" * 60)
    
    # Test preview
    await client.test_preview(SAMPLE_XDR_CONFIG)
    
    logger.info("\n" + "=" * 60)
    
    # Ask user if they want to proceed with actual implementation
    proceed = input("\n🤔 Do you want to proceed with the actual implementation? (y/N): ")
    
    if proceed.lower() == 'y':
        logger.info("\n⚠️  Note: Make sure you have valid Adobe credentials!")
        logger.info("📝 Update config_example.py with your actual credentials")
        
        # For testing, you would replace SAMPLE_CREDENTIALS with real credentials
        await client.test_implementation(SAMPLE_XDR_CONFIG, SAMPLE_CREDENTIALS)
    else:
        logger.info("\n✋ Implementation skipped. Preview and validation completed!")

if __name__ == "__main__":
    asyncio.run(main())