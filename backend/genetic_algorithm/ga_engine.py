import random
from typing import List, Tuple, Dict
from .chromosome import Chromosome
from .fitness import FitnessEvaluator
from .operations import GeneticOperations
from models.db_models import ClassSession, TimeSlot, Room, Teacher
from ontology.engine import OntologyEngine

class GeneticAlgorithmEngine:
    """Main GA optimization engine"""
    
    def __init__(self, institution_id: str, population_size: int = 100,
                 generations: int = 200, mutation_rate: float = 0.15,
                 crossover_rate: float = 0.8, elite_ratio: float = 0.1):
        self.institution_id = institution_id
        self.population_size = population_size
        self.generations = generations
        self.mutation_rate = mutation_rate
        self.crossover_rate = crossover_rate
        self.elite_ratio = elite_ratio
        
        self.population: List[Chromosome] = []
        self.best_solutions: List[Chromosome] = []
        self.fitness_evaluator = None
        self.genetic_ops = None
        self.ontology_engine = OntologyEngine(institution_id)
        self.generation_history = []
    
    def initialize(self, class_sessions: List[ClassSession], time_slots: List[TimeSlot],
                   rooms: List[Room], teachers: List[Teacher]):
        """Initialize GA"""
        self.fitness_evaluator = FitnessEvaluator(self.ontology_engine)
        self.genetic_ops = GeneticOperations(time_slots, rooms, teachers)
        
        # Extract subjects from class sessions
        subject_ids = set(cs.subject_id for cs in class_sessions)
        from models.db_models import Subject
        subjects = Subject.query.filter(Subject.id.in_(subject_ids)).all()
        
        # Create initial population
        self.population = []
        for _ in range(self.population_size):
            chromosome = Chromosome(class_sessions, time_slots, rooms, teachers, subjects)
            chromosome.initialize_random()
            self.population.append(chromosome)
        
        # Evaluate initial population
        self._evaluate_population()
    
    def _evaluate_population(self):
        """Evaluate all chromosomes"""
        for chromosome in self.population:
            chromosome.fitness_score = self.fitness_evaluator.evaluate(chromosome)
    
    def evolve(self) -> Tuple[List[Chromosome], List[Dict]]:
        """Run GA evolution"""
        for generation in range(self.generations):
            # Selection
            parents = self._selection()
            
            # Crossover and mutation
            offspring = []
            for _ in range(len(self.population) - len(parents)):
                if random.random() < self.crossover_rate:
                    parent1, parent2 = random.sample(parents, 2)
                    child = self.genetic_ops.crossover(parent1, parent2)
                else:
                    child = random.choice(parents).copy()
                
                # Mutation
                if random.random() < self.mutation_rate:
                    self.genetic_ops.mutate(child)
                
                offspring.append(child)
            
            # Evaluate offspring
            for child in offspring:
                child.fitness_score = self.fitness_evaluator.evaluate(child)
            
            # Combine and select new population
            self.population = parents + offspring
            self.population.sort(key=lambda x: x.fitness_score, reverse=True)
            self.population = self.population[:self.population_size]
            
            # Track best solution
            best = self.population[0]
            self.best_solutions.append(best.copy())
            
            # Record generation stats
            avg_fitness = sum(c.fitness_score for c in self.population) / len(self.population)
            worst_fitness = self.population[-1].fitness_score
            
            self.generation_history.append({
                'generation': generation,
                'best_fitness': best.fitness_score,
                'avg_fitness': avg_fitness,
                'worst_fitness': worst_fitness,
                'constraints_violated': best.constraints_violated
            })
            
            print(f"Gen {generation}: Best={best.fitness_score:.2f}, Avg={avg_fitness:.2f}, Violations={best.constraints_violated}")
        
        return self.best_solutions, self.generation_history
    
    def _selection(self) -> List[Chromosome]:
        """Tournament selection"""
        elite_count = max(1, int(self.population_size * self.elite_ratio))
        elite = sorted(self.population, key=lambda x: x.fitness_score, reverse=True)[:elite_count]
        
        remaining_count = self.population_size - len(elite)
        selected = [c.copy() for c in elite]
        
        for _ in range(remaining_count):
            tournament_size = 5
            tournament = random.sample(self.population, min(tournament_size, len(self.population)))
            winner = max(tournament, key=lambda x: x.fitness_score)
            selected.append(winner.copy())
        
        return selected
    
    def get_top_solutions(self, count: int = 5) -> List[Chromosome]:
        """Get top N solutions"""
        sorted_solutions = sorted(self.best_solutions, 
                                key=lambda x: x.fitness_score, reverse=True)
        return sorted_solutions[:count]