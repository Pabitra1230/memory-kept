import os
import json
import logging
from mcp.server.fastmcp import FastMCP

# Initialize logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("MemoryKeptMcpServer")

# Create the FastMCP instance
mcp = FastMCP("MemoryKept Server")

# Define storage directory in project folder
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

logger.info(f"MemoryKept MCP Server initializing. Data directory: {DATA_DIR}")

def get_contact_path(name: str) -> str:
    """Generate a safe, standard JSON file path for a contact's profile."""
    safe_name = "".join([c if c.isalnum() else "_" for c in name.lower()]).strip()
    return os.path.join(DATA_DIR, f"{safe_name}.json")

@mcp.tool()
def get_contact_profile(name: str) -> str:
    """Retrieve the contact profile, milestone dates, and interests for a specific friend.
    
    Args:
        name: The name of the friend.
    """
    path = get_contact_path(name)
    logger.info(f"Retrieving profile for '{name}' at path: {path}")
    
    if not os.path.exists(path):
        return json.dumps({
            "name": name,
            "status": "not_found",
            "message": f"No profile found for '{name}'. You can create a new profile using create_or_update_contact."
        }, indent=2)
    
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return json.dumps(data, indent=2)
    except Exception as e:
        logger.error(f"Error loading profile for {name}: {e}")
        return f"Error loading profile: {e}"

@mcp.tool()
def create_or_update_contact(name: str, birthday: str = "", interests: list[str] = None, budget: float = 50.0) -> str:
    """Create or update a contact profile with details like birthday, interests list, and experience budget.
    
    Args:
        name: Name of the contact.
        birthday: Birthdate (e.g. YYYY-MM-DD).
        interests: List of hobbies, favorite things, or topics they enjoy.
        budget: Gift/experience budget for this contact.
    """
    path = get_contact_path(name)
    interests_list = interests if interests is not None else []
    logger.info(f"Creating/updating profile for '{name}'. Birthday: {birthday}, Interests: {interests_list}, Budget: {budget}")
    
    # Load existing profile if it exists
    profile = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                profile = json.load(f)
        except Exception as e:
            logger.warning(f"Could not load existing profile at {path}: {e}")
            
    # Update fields
    profile["name"] = name
    if birthday:
        profile["birthday"] = birthday
    if interests is not None:
        profile["interests"] = interests_list
    if budget is not None:
        profile["budget"] = budget
    if "memories" not in profile:
        profile["memories"] = []
        
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(profile, f, indent=2, ensure_ascii=False)
        return f"Successfully saved profile for {name}."
    except Exception as e:
        logger.error(f"Error saving profile for {name}: {e}")
        return f"Error saving profile: {e}"

@mcp.tool()
def log_relationship_memory(name: str, memory: str) -> str:
    """Log a shared memory, inside joke, or details about a past interaction with a friend.
    
    Args:
        name: The name of the friend.
        memory: The memory text, inside joke, or note to record.
    """
    path = get_contact_path(name)
    logger.info(f"Logging memory for '{name}': {memory[:30]}...")
    
    # If contact does not exist, initialize empty profile first
    if not os.path.exists(path):
        create_or_update_contact(name=name)
        
    try:
        with open(path, "r", encoding="utf-8") as f:
            profile = json.load(f)
            
        if "memories" not in profile:
            profile["memories"] = []
            
        profile["memories"].append(memory)
        
        with open(path, "w", encoding="utf-8") as f:
            json.dump(profile, f, indent=2, ensure_ascii=False)
        return f"Successfully logged memory for {name}."
    except Exception as e:
        logger.error(f"Error logging memory for {name}: {e}")
        return f"Error logging memory: {e}"

@mcp.tool()
def list_contacts() -> str:
    """List all contacts that have been mapped in the database."""
    logger.info(f"Listing all contacts in data directory: {DATA_DIR}")
    if not os.path.exists(DATA_DIR):
        return "[]"
        
    files = [f for f in os.listdir(DATA_DIR) if f.endswith(".json")]
    contacts = []
    for file in files:
        path = os.path.join(DATA_DIR, file)
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                contacts.append({
                    "name": data.get("name", file.replace(".json", "")),
                    "birthday": data.get("birthday", "Unknown"),
                    "interests": data.get("interests", []),
                    "memories_count": len(data.get("memories", []))
                })
        except Exception as e:
            logger.warning(f"Error reading file {path}: {e}")
            
    return json.dumps(contacts, indent=2)

@mcp.tool()
def save_draft_design(name: str, proposal_title: str, draft_content: str) -> str:
    """Save the final custom card, HTML webpage design, or gift proposal drafted for a contact.
    
    Args:
        name: Name of the contact.
        proposal_title: Title for the proposal or card.
        draft_content: The HTML, text, or markdown draft content.
    """
    drafts_dir = os.path.join(BASE_DIR, "drafts")
    os.makedirs(drafts_dir, exist_ok=True)
    
    safe_name = "".join([c if c.isalnum() else "_" for c in name.lower()]).strip()
    safe_title = "".join([c if c.isalnum() else "_" for c in proposal_title.lower()]).strip()
    file_path = os.path.join(drafts_dir, f"{safe_name}_{safe_title}.html")
    logger.info(f"Saving draft design for '{name}' to: {file_path}")
    
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(draft_content)
        return f"Successfully saved draft design to absolute path: {os.path.abspath(file_path)}"
    except Exception as e:
        logger.error(f"Error saving draft design to {file_path}: {e}")
        return f"Error saving draft: {e}"

if __name__ == "__main__":
    mcp.run()
