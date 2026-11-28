"""
OWL Ontology Loader
Loads Protégé-created OWL file and provides access to ontology
"""

from owlready2 import *
import logging
from typing import List, Dict, Optional
from pathlib import Path

logger = logging.getLogger(__name__)

class OWLOntologyLoader:
    """Load and manage OWL ontology from Protégé"""
    
    def __init__(self, ontology_file_path: str = None):
        """
        Initialize OWL ontology loader
        
        Args:
            ontology_file_path: Path to academic-timetable.owl file
        """
        if ontology_file_path is None:
            # Default to the OWL file bundled alongside this module.
            module_dir = Path(__file__).resolve().parent
            ontology_file_path = module_dir / "academic-timetable.owl"
        else:
            ontology_file_path = Path(ontology_file_path)

        if not ontology_file_path.exists():
            fallback_path = Path(__file__).resolve().parent / "academic-timetable.owl"
            if fallback_path.exists():
                ontology_file_path = fallback_path
        
        self.ontology_path = ontology_file_path
        self.ontology = None
        self.namespace = None
        self.classes = {}
        self.properties = {}
        self.constraints = []
        
        self._load_ontology()
    
    def _load_ontology(self):
        """Load OWL ontology file"""
        try:
            logger.info(f"Loading OWL ontology from: {self.ontology_path}")
            
            # Load ontology
            self.ontology = get_ontology(str(self.ontology_path)).load()
            
            # Get namespace from the loaded ontology instead of relying on one
            # fixed Protégé IRI.
            self.namespace = self.ontology.get_namespace(self.ontology.base_iri)
            
            logger.info(f"✅ OWL ontology loaded successfully")
            logger.info(f"   Namespace: {self.namespace.base_iri}")
            
            # Extract classes
            self._extract_classes()
            
            # Extract properties
            self._extract_properties()
            
            # Extract constraints
            self._extract_constraints()
            
        except FileNotFoundError:
            logger.error(f"❌ Ontology file not found: {self.ontology_path}")
            raise
        except Exception as e:
            logger.error(f"❌ Error loading ontology: {str(e)}")
            raise

    def _entity_name(self, entity) -> str:
        """Return a readable name for OWL entities and Python datatype ranges."""
        if hasattr(entity, "name"):
            return entity.name
        if entity is int:
            return "integer"
        if entity is str:
            return "string"
        if entity is bool:
            return "boolean"
        if entity is float:
            return "float"
        return str(entity)
    
    def _extract_classes(self):
        """Extract all classes from ontology"""
        try:
            # Get all classes
            for cls in self.ontology.classes():
                class_name = cls.name
                self.classes[class_name] = {
                    'name': class_name,
                    'iri': str(cls.iri),
                    'comment': cls.comment[0] if cls.comment else None,
                    'label': cls.label[0] if cls.label else class_name,
                    'parents': [p.name for p in cls.is_a if isinstance(p, ThingClass)],
                    'children': []
                }
            
            # Add children info
            for parent_name, parent_info in self.classes.items():
                for child_name, child_info in self.classes.items():
                    if parent_name in child_info['parents']:
                        parent_info['children'].append(child_name)
            
            logger.info(f"✅ Extracted {len(self.classes)} classes")
            
        except Exception as e:
            logger.error(f"Error extracting classes: {str(e)}")
    
    def _extract_properties(self):
        """Extract all properties from ontology"""
        try:
            # Object properties
            for prop in self.ontology.object_properties():
                prop_name = prop.name
                self.properties[prop_name] = {
                    'name': prop_name,
                    'type': 'object',
                    'iri': str(prop.iri),
                    'domain': [self._entity_name(d) for d in prop.domain] if prop.domain else [],
                    'range': [self._entity_name(r) for r in prop.range] if prop.range else [],
                    'comment': prop.comment[0] if prop.comment else None,
                    'label': prop.label[0] if prop.label else prop_name
                }
            
            # Data properties
            for prop in self.ontology.data_properties():
                prop_name = prop.name
                self.properties[prop_name] = {
                    'name': prop_name,
                    'type': 'data',
                    'iri': str(prop.iri),
                    'domain': [self._entity_name(d) for d in prop.domain] if prop.domain else [],
                    'range': [self._entity_name(r) for r in prop.range] if prop.range else [],
                    'comment': prop.comment[0] if prop.comment else None,
                    'label': prop.label[0] if prop.label else prop_name
                }
            
            logger.info(f"✅ Extracted {len(self.properties)} properties")
            
        except Exception as e:
            logger.error(f"Error extracting properties: {str(e)}")
    
    def _extract_constraints(self):
        """Extract constraint classes"""
        try:
            # Hard constraints
            if 'HardConstraint' in self.classes:
                hard_constraint_class = self.namespace.HardConstraint
                for child_cls in hard_constraint_class.subclasses():
                    self.constraints.append({
                        'name': child_cls.name,
                        'type': 'hard',
                        'comment': child_cls.comment[0] if child_cls.comment else None
                    })
            
            # Soft constraints
            if 'SoftConstraint' in self.classes:
                soft_constraint_class = self.namespace.SoftConstraint
                for child_cls in soft_constraint_class.subclasses():
                    self.constraints.append({
                        'name': child_cls.name,
                        'type': 'soft',
                        'comment': child_cls.comment[0] if child_cls.comment else None
                    })
            
            logger.info(f"✅ Extracted {len(self.constraints)} constraints")
            
        except Exception as e:
            logger.error(f"Error extracting constraints: {str(e)}")
    
    def get_class(self, class_name: str) -> Dict:
        """Get class information"""
        return self.classes.get(class_name)
    
    def get_all_classes(self) -> Dict:
        """Get all classes"""
        return self.classes
    
    def get_property(self, prop_name: str) -> Dict:
        """Get property information"""
        return self.properties.get(prop_name)
    
    def get_all_properties(self) -> Dict:
        """Get all properties"""
        return self.properties
    
    def get_constraints(self) -> List[Dict]:
        """Get all constraints"""
        return self.constraints
    
    def get_hard_constraints(self) -> List[Dict]:
        """Get only hard constraints"""
        return [c for c in self.constraints if c['type'] == 'hard']
    
    def get_soft_constraints(self) -> List[Dict]:
        """Get only soft constraints"""
        return [c for c in self.constraints if c['type'] == 'soft']
    
    def validate_entity(self, entity_name: str, entity_type: str, attributes: Dict) -> tuple[bool, List[str]]:
        """
        Validate entity against ontology
        
        Args:
            entity_name: Name of entity (e.g., "Teacher")
            entity_type: Type of entity (e.g., "class", "property")
            attributes: Attributes to validate
        
        Returns:
            (is_valid, errors)
        """
        errors = []
        
        if entity_type == 'class':
            if entity_name not in self.classes:
                errors.append(f"Class '{entity_name}' not found in ontology")
            
            # Validate required properties for this class
            class_info = self.classes.get(entity_name)
            if class_info:
                # Get properties that apply to this class
                applicable_props = [p for p in self.properties.values() 
                                   if entity_name in p.get('domain', [])]
                
                # Check if all required attributes are present
                for prop in applicable_props:
                    if prop['name'] not in attributes:
                        errors.append(f"Required property '{prop['name']}' missing for {entity_name}")
        
        return len(errors) == 0, errors
    
    def print_ontology_info(self):
        """Print ontology statistics"""
        print("\n" + "="*80)
        print("📚 OWL ONTOLOGY INFORMATION")
        print("="*80)
        print(f"\n📦 Classes ({len(self.classes)}):")
        for name, info in sorted(self.classes.items()):
            print(f"   • {name}")
            if info['comment']:
                print(f"     └─ {info['comment']}")
        
        print(f"\n🔗 Properties ({len(self.properties)}):")
        for name, info in sorted(self.properties.items()):
            print(f"   • {name} ({info['type']})")
            if info['domain']:
                print(f"     └─ Domain: {', '.join(info['domain'])}")
            if info['range']:
                print(f"     └─ Range: {', '.join(info['range'])}")
        
        print(f"\n📋 Constraints ({len(self.constraints)}):")
        hard = self.get_hard_constraints()
        soft = self.get_soft_constraints()
        print(f"   Hard Constraints ({len(hard)}):")
        for c in hard:
            print(f"     • {c['name']}")
        print(f"   Soft Constraints ({len(soft)}):")
        for c in soft:
            print(f"     • {c['name']}")
        
        print("\n" + "="*80 + "\n")
